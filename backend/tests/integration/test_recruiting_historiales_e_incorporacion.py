"""Estructura de datos de la Prioridad 2 de Recruiting (solo modelos y esquema, todavía sin lógica ni pantallas):

- recruiting_historial_estados_busqueda: cada cambio de estado de una búsqueda (suspensión, reapertura, cancelación...).
- recruiting_gestionBusqueda.fecha_incorporacion y sus columnas de confirmación: la incorporación real de la persona, por
  postulación (candidato + búsqueda).
- recruiting_historial_incorporaciones: auditoría de cada confirmación o corrección de esa fecha.

Se prueba contra el esquema que arman los modelos; que las migraciones den el mismo esquema, y su paso sobre datos
existentes, lo prueba test_migraciones.py."""

import uuid
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from backend.modules.recruiting.models import (
    CATEGORIAS_MOTIVO_ESTADO_BUSQUEDA,
    Candidato,
    GestionBusqueda,
    HistorialEstadoBusqueda,
    HistorialIncorporacion,
    Solicitud,
)

pytestmark = pytest.mark.integration

AHORA = datetime(2026, 12, 1, 10, 0, 0)


@pytest.fixture
def empresa(data_factory):
    return data_factory.empresa()


@pytest.fixture
def usuario(data_factory, empresa):
    u = data_factory.usuario()
    data_factory.asignar_empresa(u, empresa)
    return u


class Datos:
    def __init__(self, session, empresa):
        self.session = session
        self.empresa = empresa

    def _guardar(self, objeto):
        self.session.add(objeto)
        self.session.flush()
        return objeto

    def busqueda(self, vacantes=1, empresa=None):
        return self._guardar(
            Solicitud(
                empresa_id=(empresa or self.empresa).id,
                cliente="ACME",
                titulo=f"Busqueda {uuid.uuid4().hex[:6]}",
                estado="Abierta",
                vacantes=vacantes,
            )
        )

    def postulacion(self, busqueda, **extra):
        candidato = self._guardar(
            Candidato(
                empresa_id=busqueda.empresa_id,
                nombre="Ana",
                apellido="Perez",
                email=f"{uuid.uuid4().hex}@example.com",
            )
        )
        return self._guardar(
            GestionBusqueda(
                empresa_id=busqueda.empresa_id, oportunidad_id=busqueda.id, candidato_id=candidato.id, **extra
            )
        )

    def cambio(self, busqueda, anterior, nuevo, cuando, usuario=None, **extra):
        return self._guardar(
            HistorialEstadoBusqueda(
                empresa_id=busqueda.empresa_id,
                oportunidad_id=busqueda.id,
                estado_anterior=anterior,
                estado_nuevo=nuevo,
                fecha_cambio=cuando,
                usuario_id=usuario.id if usuario else None,
                **extra,
            )
        )


@pytest.fixture
def datos(db_session, empresa):
    return Datos(db_session, empresa)


def _rechaza(db_session, cambio):
    """La base rechaza lo que hace `cambio` (en su propio savepoint: el resto del test sigue con sus datos)."""
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            cambio()
            db_session.flush()


# --- Historial de estados de las búsquedas ------------------------------------------------------------------------------------


def test_una_busqueda_acumula_todos_sus_cambios_y_se_reconstruye_en_orden(db_session, datos, usuario):
    busqueda = datos.busqueda()
    # insertados fuera de orden a propósito: la cronología sale de la fecha y hora del cambio
    datos.cambio(busqueda, "Suspendida", "Abierta", AHORA + timedelta(days=10), usuario, motivo_categoria="otros")
    datos.cambio(busqueda, "Abierta", "Suspendida", AHORA, usuario, motivo_categoria="presupuesto", motivo_descripcion="Congelada")
    datos.cambio(busqueda, "Abierta", "Cancelada", AHORA + timedelta(days=20), usuario, motivo_categoria="decision_cliente")

    historial = (
        db_session.query(HistorialEstadoBusqueda)
        .filter_by(oportunidad_id=busqueda.id)
        .order_by(HistorialEstadoBusqueda.fecha_cambio)
        .all()
    )

    assert [(h.estado_anterior, h.estado_nuevo) for h in historial] == [
        ("Abierta", "Suspendida"),
        ("Suspendida", "Abierta"),
        ("Abierta", "Cancelada"),
    ]
    assert historial[0].motivo_descripcion == "Congelada" and historial[0].created_at is not None
    assert {h.usuario_id for h in historial} == {usuario.id}


def test_el_primer_registro_puede_no_tener_estado_anterior_ni_usuario_ni_motivo(db_session, datos):
    """Lo anterior a esta tabla no se reconstruye: nada obliga a inventar un estado, un usuario o un motivo."""
    cambio = datos.cambio(datos.busqueda(), None, "Abierta", AHORA)

    db_session.refresh(cambio)

    assert (cambio.estado_anterior, cambio.usuario_id, cambio.motivo_categoria, cambio.motivo_descripcion) == (None,) * 4


@pytest.mark.parametrize("categoria", CATEGORIAS_MOTIVO_ESTADO_BUSQUEDA)
def test_las_seis_categorias_de_motivo_se_aceptan(db_session, datos, categoria):
    datos.cambio(datos.busqueda(), "Abierta", "Suspendida", AHORA, motivo_categoria=categoria)


def test_las_categorias_son_las_seis_pedidas():
    assert set(CATEGORIAS_MOTIVO_ESTADO_BUSQUEDA) == {
        "decision_cliente",
        "cambio_prioridades",
        "presupuesto",
        "cubierta_otro_medio",
        "decision_recruiting",
        "otros",
    }


@pytest.mark.parametrize(
    "anterior, nuevo, categoria",
    [
        ("Abierta", "Congelada", None),  # estado que no existe
        ("Inventada", "Abierta", None),
        ("Abierta", "Abierta", None),  # no es un cambio
        ("Abierta", "Suspendida", "porque si"),  # categoría que no es del catálogo
    ],
)
def test_la_base_rechaza_estados_y_categorias_invalidos(db_session, datos, anterior, nuevo, categoria):
    busqueda = datos.busqueda()
    _rechaza(db_session, lambda: datos.cambio(busqueda, anterior, nuevo, AHORA, motivo_categoria=categoria))


def test_el_historial_exige_empresa_busqueda_y_usuario_existentes(db_session, datos, empresa):
    busqueda = datos.busqueda()
    sin_busqueda = HistorialEstadoBusqueda(
        empresa_id=empresa.id, oportunidad_id=uuid.uuid4(), estado_nuevo="Abierta", fecha_cambio=AHORA
    )
    _rechaza(db_session, lambda: db_session.add(sin_busqueda))
    sin_empresa = HistorialEstadoBusqueda(
        empresa_id=uuid.uuid4(), oportunidad_id=busqueda.id, estado_nuevo="Abierta", fecha_cambio=AHORA
    )
    _rechaza(db_session, lambda: db_session.add(sin_empresa))
    sin_usuario = HistorialEstadoBusqueda(
        empresa_id=empresa.id, oportunidad_id=busqueda.id, estado_nuevo="Abierta", fecha_cambio=AHORA, usuario_id=uuid.uuid4()
    )
    _rechaza(db_session, lambda: db_session.add(sin_usuario))


def test_el_historial_no_se_mezcla_entre_busquedas_ni_empresas(db_session, datos, data_factory):
    propia, otra = datos.busqueda(), datos.busqueda()
    ajena = Datos(db_session, data_factory.empresa()).busqueda()
    datos.cambio(propia, "Abierta", "Suspendida", AHORA)
    datos.cambio(otra, "Abierta", "Cancelada", AHORA)
    datos.cambio(ajena, "Abierta", "Cancelada", AHORA)

    de_la_propia = db_session.query(HistorialEstadoBusqueda).filter_by(oportunidad_id=propia.id).all()
    de_la_empresa = db_session.query(HistorialEstadoBusqueda).filter_by(empresa_id=datos.empresa.id).count()

    assert [h.estado_nuevo for h in de_la_propia] == ["Suspendida"]
    assert de_la_empresa == 2


def test_las_relaciones_del_historial_se_cargan_a_pedido(db_session, datos, usuario):
    busqueda = datos.busqueda()
    datos.cambio(busqueda, "Abierta", "Suspendida", AHORA, usuario)
    db_session.expire_all()

    cambio = (
        db_session.query(HistorialEstadoBusqueda)
        .options(joinedload(HistorialEstadoBusqueda.oportunidad), joinedload(HistorialEstadoBusqueda.usuario_rel))
        .one()
    )

    assert cambio.oportunidad.id == busqueda.id and cambio.usuario_rel.id == usuario.id


# --- Fecha real de incorporación (por postulación) ----------------------------------------------------------------------------


def test_las_postulaciones_existentes_quedan_sin_incorporacion_confirmada(db_session, datos):
    """Nada se completa con fechas inventadas: sin confirmar es NULL en todas las columnas nuevas."""
    postulacion = datos.postulacion(datos.busqueda(), etapa_actual="Ingreso", estado="Ingreso confirmado")

    db_session.refresh(postulacion)

    assert postulacion.fecha_incorporacion is None
    assert postulacion.ingreso_confirmado_at is None and postulacion.ingreso_confirmado_por_id is None
    assert postulacion.fecha_incorporacion_actualizada_at is None
    assert postulacion.fecha_incorporacion_actualizada_por_id is None


def test_la_incorporacion_guarda_fecha_confirmacion_y_responsables_y_es_independiente_de_la_etapa(db_session, datos, usuario):
    postulacion = datos.postulacion(datos.busqueda(), etapa_actual="Ingreso", fecha_cambio_etapa=AHORA)
    postulacion.fecha_incorporacion = date(2027, 1, 4)  # empieza a trabajar un mes después de llegar a Ingreso
    postulacion.ingreso_confirmado_at = AHORA
    postulacion.ingreso_confirmado_por_id = usuario.id
    postulacion.fecha_incorporacion_actualizada_at = AHORA
    postulacion.fecha_incorporacion_actualizada_por_id = usuario.id
    db_session.flush()
    db_session.refresh(postulacion)

    assert postulacion.fecha_incorporacion == date(2027, 1, 4)
    assert postulacion.fecha_incorporacion > postulacion.fecha_cambio_etapa.date()
    assert postulacion.ingreso_confirmado_por_id == usuario.id == postulacion.fecha_incorporacion_actualizada_por_id


def test_la_fecha_de_incorporacion_y_su_confirmacion_van_juntas(db_session, datos):
    postulacion = datos.postulacion(datos.busqueda())

    def fecha_sin_confirmacion():
        postulacion.fecha_incorporacion = date(2027, 1, 4)

    def confirmacion_sin_fecha():
        postulacion.ingreso_confirmado_at = AHORA

    _rechaza(db_session, fecha_sin_confirmacion)
    _rechaza(db_session, confirmacion_sin_fecha)


def test_el_usuario_que_confirma_debe_existir(db_session, datos):
    postulacion = datos.postulacion(datos.busqueda())

    def confirmar_con_un_usuario_inexistente():
        postulacion.fecha_incorporacion = date(2027, 1, 4)
        postulacion.ingreso_confirmado_at = AHORA
        postulacion.ingreso_confirmado_por_id = uuid.uuid4()

    _rechaza(db_session, confirmar_con_un_usuario_inexistente)


def test_el_usuario_de_la_ultima_actualizacion_debe_existir(db_session, datos):
    postulacion = datos.postulacion(datos.busqueda())

    def actualizar_con_un_usuario_inexistente():
        postulacion.fecha_incorporacion = date(2027, 1, 4)
        postulacion.ingreso_confirmado_at = AHORA
        postulacion.fecha_incorporacion_actualizada_por_id = uuid.uuid4()

    _rechaza(db_session, actualizar_con_un_usuario_inexistente)


def test_varias_vacantes_cada_postulacion_lleva_su_propia_incorporacion(db_session, datos, usuario):
    busqueda = datos.busqueda(vacantes=3)
    ingresos = [date(2027, 1, 4), date(2027, 1, 18), date(2027, 2, 1)]
    for fecha in ingresos:
        p = datos.postulacion(busqueda, etapa_actual="Ingreso")
        p.fecha_incorporacion, p.ingreso_confirmado_at, p.ingreso_confirmado_por_id = fecha, AHORA, usuario.id
    datos.postulacion(busqueda)  # otra persona que sigue en proceso: no cubre ninguna vacante
    db_session.flush()

    cubiertas = (
        db_session.query(GestionBusqueda)
        .filter(GestionBusqueda.oportunidad_id == busqueda.id, GestionBusqueda.fecha_incorporacion.isnot(None))
        .order_by(GestionBusqueda.fecha_incorporacion)
        .all()
    )

    assert [p.fecha_incorporacion for p in cubiertas] == ingresos
    assert len({p.candidato_id for p in cubiertas}) == 3  # tres personas distintas, una sola búsqueda
    # lo pendiente se deduce de las vacantes (sin un contador aparte que se desincronice)
    assert int(busqueda.vacantes) - len(cubiertas) == 0
    assert db_session.query(Solicitud).filter_by(id=busqueda.id).count() == 1


def test_una_persona_no_ocupa_dos_veces_la_misma_busqueda(db_session, datos):
    postulacion = datos.postulacion(datos.busqueda(vacantes=2))

    _rechaza(
        db_session,
        lambda: db_session.add(
            GestionBusqueda(
                empresa_id=postulacion.empresa_id,
                oportunidad_id=postulacion.oportunidad_id,
                candidato_id=postulacion.candidato_id,
            )
        ),
    )


# --- Auditoría de la fecha de incorporación ---------------------------------------------------------------------------------


def _auditar(datos, postulacion, anterior, nueva, cuando, usuario=None, motivo=None):
    return datos._guardar(
        HistorialIncorporacion(
            empresa_id=postulacion.empresa_id,
            gestion_id=postulacion.id,
            fecha_anterior=anterior,
            fecha_nueva=nueva,
            fecha_modificacion=cuando,
            usuario_id=usuario.id if usuario else None,
            motivo=motivo,
        )
    )


def test_cada_correccion_de_la_fecha_queda_registrada_y_se_reconstruye(db_session, datos, usuario):
    postulacion = datos.postulacion(datos.busqueda())
    _auditar(datos, postulacion, date(2027, 1, 4), date(2027, 1, 11), AHORA + timedelta(days=5), usuario, "Cambio de fecha acordado")
    _auditar(datos, postulacion, None, date(2027, 1, 4), AHORA, usuario)  # la primera confirmación: sin fecha anterior
    _auditar(datos, postulacion, date(2027, 1, 11), date(2027, 1, 18), AHORA + timedelta(days=9), usuario, "Demora del candidato")

    cronologia = (
        db_session.query(HistorialIncorporacion)
        .filter_by(gestion_id=postulacion.id)
        .order_by(HistorialIncorporacion.fecha_modificacion)
        .all()
    )

    assert [(h.fecha_anterior, h.fecha_nueva) for h in cronologia] == [
        (None, date(2027, 1, 4)),
        (date(2027, 1, 4), date(2027, 1, 11)),
        (date(2027, 1, 11), date(2027, 1, 18)),
    ]
    assert [h.motivo for h in cronologia] == [None, "Cambio de fecha acordado", "Demora del candidato"]
    assert all(h.usuario_id == usuario.id for h in cronologia)


def test_la_auditoria_no_admite_un_cambio_que_no_cambia_nada(db_session, datos):
    postulacion = datos.postulacion(datos.busqueda())
    _rechaza(db_session, lambda: _auditar(datos, postulacion, date(2027, 1, 4), date(2027, 1, 4), AHORA))


def test_la_auditoria_exige_postulacion_empresa_y_usuario_existentes(db_session, datos, empresa):
    postulacion = datos.postulacion(datos.busqueda())
    base = dict(fecha_nueva=date(2027, 1, 4), fecha_modificacion=AHORA)
    _rechaza(db_session, lambda: db_session.add(HistorialIncorporacion(empresa_id=empresa.id, gestion_id=uuid.uuid4(), **base)))
    _rechaza(db_session, lambda: db_session.add(HistorialIncorporacion(empresa_id=uuid.uuid4(), gestion_id=postulacion.id, **base)))
    _rechaza(
        db_session,
        lambda: db_session.add(
            HistorialIncorporacion(empresa_id=empresa.id, gestion_id=postulacion.id, usuario_id=uuid.uuid4(), **base)
        ),
    )


def test_la_auditoria_sigue_a_la_postulacion_aunque_se_la_quite_de_la_busqueda(db_session, datos):
    """La postulación se da de baja con deleted_at (nunca se borra la fila): su auditoría queda intacta."""
    postulacion = datos.postulacion(datos.busqueda())
    _auditar(datos, postulacion, None, date(2027, 1, 4), AHORA)
    postulacion.deleted_at, postulacion.activo = AHORA, False
    db_session.flush()

    assert db_session.query(HistorialIncorporacion).filter_by(gestion_id=postulacion.id).count() == 1
    assert db_session.query(HistorialIncorporacion).options(joinedload(HistorialIncorporacion.gestion)).one().gestion.id == postulacion.id
