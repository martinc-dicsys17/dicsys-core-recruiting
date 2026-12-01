"""Circuito operativo de la Prioridad 2 de Recruiting: el historial de estados de las búsquedas, la incorporación real de
cada postulación y las búsquedas con varias vacantes.

- Cada cambio de estado (alta, suspensión, reapertura, cancelación, cierre) deja su movimiento en
  recruiting_historial_estados_busqueda, con el usuario de la sesión, en la misma transacción que el cambio.
- Llegar a Ingreso no es empezar a trabajar: la incorporación se confirma aparte (con su fecha real) y se corrige con motivo,
  y cada paso queda en recruiting_historial_incorporaciones.
- La búsqueda se cierra como Ganada al confirmar la última vacante, no al llegar el primer candidato a Ingreso; no se pasa
  del cupo ni con pedidos simultáneos."""

import threading
import uuid
from datetime import date

import pytest
from sqlalchemy.orm import sessionmaker

from backend.database import engine
from backend.modules.empresa.models import core_usuario_empresa
from backend.modules.recruiting import estados_busqueda_services, incorporaciones_services
from backend.modules.recruiting.estados_busqueda_services import EstadoBusquedaService
from backend.modules.recruiting.incorporaciones_services import IncorporacionService
from backend.modules.recruiting.models import (
    CATEGORIAS_MOTIVO_ESTADO_BUSQUEDA,
    Candidato,
    GestionBusqueda,
    HistorialEstadoBusqueda,
    HistorialIncorporacion,
    Postulacion,
    Solicitud,
)
from backend.modules.recruiting.schemas import CategoriaMotivoEstado, IncorporacionConfirmar
from backend.modules.usuarios.models import Usuario
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

URL = "/api/v1/recruiting/oportunidades"
PERMISOS = ["recruiting", "recruiting.oportunidades", "recruiting.gestion_busquedas", "recruiting.candidatos"]
HOY = date(2026, 12, 15)
APERTURA = date(2026, 11, 1)


@pytest.fixture(autouse=True)
def _hoy(monkeypatch):
    monkeypatch.setattr(incorporaciones_services, "fecha_hoy", lambda: HOY)


@pytest.fixture
def empresa(data_factory):
    return data_factory.empresa()


@pytest.fixture
def usuario_con_grupo(data_factory, empresa):
    externos = []  # el grupo EXTERNOS tiene nombre único: se crea una vez por prueba

    def crear(nombre_grupo="Recruiting", permisos=PERMISOS, empresa_del_usuario=None, nombre="Test"):
        destino = empresa_del_usuario or empresa
        usuario = data_factory.usuario(nombre=nombre, apellido="Recruiter")
        if nombre_grupo == "EXTERNOS" and externos:
            grupo = externos[0]
        else:
            grupo = data_factory.grupo(
                nombre=nombre_grupo if nombre_grupo == "EXTERNOS" else f"{nombre_grupo} {uuid.uuid4().hex[:6]}"
            )
            data_factory.permisos(grupo, permisos)
            if nombre_grupo == "EXTERNOS":
                externos.append(grupo)
        data_factory.asignar_empresa(usuario, destino)
        data_factory.asignar_grupo(usuario, grupo, destino)
        return usuario

    return crear


@pytest.fixture
def reclutador(usuario_con_grupo):
    return usuario_con_grupo("Recruiting", nombre="Rita")


@pytest.fixture
def externo(usuario_con_grupo):
    return usuario_con_grupo("EXTERNOS")


@pytest.fixture
def headers(reclutador, empresa):
    return auth_headers(reclutador, empresa)


@pytest.fixture
def busqueda(db_session):
    def crear(empresa, *, vacantes=1, estado="Abierta", fecha_creacion=APERTURA, externo=None):
        guardada = Solicitud(
            empresa_id=empresa.id,
            id_busqueda=f"OP-{uuid.uuid4().hex[:6].upper()}",
            cliente="ACME",
            titulo=f"Busqueda {uuid.uuid4().hex[:6]}",
            estado=estado,
            vacantes=vacantes,
            fecha_creacion=fecha_creacion,
            externo_id=externo.id if externo else None,
        )
        db_session.add(guardada)
        db_session.commit()
        return guardada

    return crear


@pytest.fixture
def postulacion(db_session):
    """Una persona en la búsqueda (por defecto ya en la etapa Ingreso, sin incorporación confirmada)."""

    def crear(busqueda, *, etapa="Ingreso", blacklist=False):
        candidato = Candidato(
            empresa_id=busqueda.empresa_id,
            nombre="Ana",
            apellido="Perez",
            email=f"{uuid.uuid4().hex}@example.com",
            estado="Activo",
            is_blacklist=blacklist,
        )
        db_session.add(candidato)
        db_session.flush()
        gestion = GestionBusqueda(
            empresa_id=busqueda.empresa_id,
            oportunidad_id=busqueda.id,
            candidato_id=candidato.id,
            etapa_actual=etapa,
            estado="Ingreso confirmado" if etapa == "Ingreso" else "En proceso",
        )
        db_session.add(gestion)
        db_session.add(
            Postulacion(
                empresa_id=busqueda.empresa_id, candidato_id=candidato.id, solicitud_id=busqueda.id, etapa=etapa
            )
        )
        db_session.commit()
        return gestion

    return crear


def url_incorporacion(g) -> str:
    return f"{URL}/{g.oportunidad_id}/candidatos/{g.candidato_id}/incorporacion"


def confirmar(client, g, headers, fecha="2026-12-10", **extra):
    return client.post(url_incorporacion(g), json={"fecha_incorporacion": fecha, **extra}, headers=headers)


def corregir(client, g, headers, fecha="2026-12-12", motivo="Se ajusto la fecha de alta"):
    return client.put(url_incorporacion(g), json={"fecha_incorporacion": fecha, "motivo": motivo}, headers=headers)


def movimientos(db_session, busqueda):
    db_session.expire_all()
    return (
        db_session.query(HistorialEstadoBusqueda)
        .filter(HistorialEstadoBusqueda.oportunidad_id == busqueda.id)
        .order_by(HistorialEstadoBusqueda.fecha_cambio.asc(), HistorialEstadoBusqueda.created_at.asc())
        .all()
    )


def auditoria(db_session, gestion):
    db_session.expire_all()
    return (
        db_session.query(HistorialIncorporacion)
        .filter(HistorialIncorporacion.gestion_id == gestion.id)
        .order_by(HistorialIncorporacion.fecha_modificacion.asc())
        .all()
    )


def cambiar_estado(client, busqueda, headers, estado, categoria=None, descripcion=None):
    cuerpo = {"estado": estado}
    if categoria:
        cuerpo["motivo_categoria"] = categoria
    if descripcion:
        cuerpo["motivo_descripcion"] = descripcion
    return client.put(f"{URL}/{busqueda.id}", json=cuerpo, headers=headers)


# --- Historial de estados ---------------------------------------------------------------------------------------------


def test_las_categorias_del_contrato_son_las_del_modelo():
    assert set(CategoriaMotivoEstado.__args__) == set(CATEGORIAS_MOTIVO_ESTADO_BUSQUEDA)


def test_crear_una_busqueda_registra_su_estado_inicial_con_el_usuario(client, db_session, headers, reclutador):
    respuesta = client.post(URL, json={"cliente": "ACME", "titulo": "Backend Python"}, headers=headers)

    assert respuesta.status_code == 201
    creada = db_session.get(Solicitud, uuid.UUID(respuesta.json()["id"]))
    [alta] = movimientos(db_session, creada)
    assert (alta.estado_anterior, alta.estado_nuevo, alta.usuario_id, alta.empresa_id) == (
        None,
        "Abierta",
        reclutador.id,
        creada.empresa_id,
    )
    assert (alta.motivo_categoria, alta.motivo_descripcion) == (None, None)


def test_no_se_crea_una_busqueda_ganada_porque_solo_se_alcanza_por_incorporaciones(client, db_session, headers):
    respuesta = client.post(URL, json={"cliente": "ACME", "titulo": "Alta Ganada", "estado": "Ganada"}, headers=headers)

    assert respuesta.status_code == 400 and "Ganada" in respuesta.json()["detail"]
    assert db_session.query(HistorialEstadoBusqueda).count() == 0


@pytest.mark.parametrize("estado", ["Pre-ingreso", "Suspendida", "Cancelada"])
def test_una_busqueda_dada_de_alta_en_otro_estado_registra_ese_estado_inicial_sin_motivo(
    client, db_session, headers, estado
):
    respuesta = client.post(URL, json={"cliente": "ACME", "titulo": f"Alta {estado}", "estado": estado}, headers=headers)

    assert respuesta.status_code == 201
    [alta] = movimientos(db_session, db_session.get(Solicitud, uuid.UUID(respuesta.json()["id"])))
    assert (alta.estado_anterior, alta.estado_nuevo, alta.motivo_categoria) == (None, estado, None)


def test_suspender_guarda_el_motivo_y_quien_lo_hizo(client, db_session, empresa, headers, reclutador, busqueda):
    b = busqueda(empresa)

    respuesta = cambiar_estado(client, b, headers, "Suspendida", "presupuesto", "  Se congeló   el presupuesto  ")

    assert respuesta.status_code == 200 and respuesta.json()["estado"] == "Suspendida"
    [mov] = movimientos(db_session, b)
    assert (mov.estado_anterior, mov.estado_nuevo, mov.usuario_id) == ("Abierta", "Suspendida", reclutador.id)
    assert (mov.motivo_categoria, mov.motivo_descripcion) == ("presupuesto", "Se congeló el presupuesto")
    assert mov.fecha_cambio is not None


@pytest.mark.parametrize("estado", ["Suspendida", "Cancelada"])
def test_suspender_o_cancelar_sin_categoria_se_rechaza_y_no_cambia_nada(client, db_session, empresa, headers, busqueda, estado):
    b = busqueda(empresa)

    respuesta = cambiar_estado(client, b, headers, estado)

    assert respuesta.status_code == 400 and "categoría" in respuesta.json()["detail"]
    db_session.refresh(b)
    assert b.estado == "Abierta" and movimientos(db_session, b) == []


def test_una_categoria_que_no_es_del_catalogo_se_rechaza(client, db_session, empresa, headers, busqueda):
    b = busqueda(empresa)

    respuesta = cambiar_estado(client, b, headers, "Cancelada", "porque_si")

    assert respuesta.status_code == 422
    db_session.refresh(b)
    assert b.estado == "Abierta"


def test_reabrir_conserva_el_motivo_de_la_suspension_anterior(client, db_session, empresa, headers, busqueda):
    b = busqueda(empresa)
    assert cambiar_estado(client, b, headers, "Suspendida", "cambio_prioridades", "Cambio el foco").status_code == 200

    reabierta = cambiar_estado(client, b, headers, "Abierta")

    assert reabierta.status_code == 200 and reabierta.json()["estado"] == "Abierta"
    suspension, reapertura = movimientos(db_session, b)
    assert (suspension.estado_nuevo, suspension.motivo_categoria, suspension.motivo_descripcion) == (
        "Suspendida",
        "cambio_prioridades",
        "Cambio el foco",
    )
    assert (reapertura.estado_anterior, reapertura.estado_nuevo, reapertura.motivo_categoria) == (
        "Suspendida",
        "Abierta",
        None,
    )


def test_cancelar_guarda_el_motivo_y_no_elimina_la_busqueda(client, db_session, empresa, headers, busqueda):
    b = busqueda(empresa)

    respuesta = cambiar_estado(client, b, headers, "Cancelada", "cubierta_otro_medio")

    assert respuesta.status_code == 200
    [mov] = movimientos(db_session, b)
    assert (mov.estado_nuevo, mov.motivo_categoria) == ("Cancelada", "cubierta_otro_medio")
    db_session.refresh(b)
    assert b.deleted_at is None


def test_guardar_el_mismo_estado_no_registra_un_movimiento(client, db_session, empresa, headers, busqueda):
    b = busqueda(empresa)

    assert cambiar_estado(client, b, headers, "Abierta").status_code == 200
    assert client.put(f"{URL}/{b.id}", json={"descripcion": "Otra"}, headers=headers).status_code == 200

    assert movimientos(db_session, b) == []


def test_el_historial_se_consulta_en_orden_con_el_nombre_de_quien_cambio_el_estado(
    client, db_session, empresa, headers, reclutador, busqueda
):
    b = busqueda(empresa)
    cambiar_estado(client, b, headers, "Pre-ingreso")
    cambiar_estado(client, b, headers, "Suspendida", "otros", "Detalle")
    cambiar_estado(client, b, headers, "Abierta")

    respuesta = client.get(f"{URL}/{b.id}/historial-estados", headers=headers)

    assert respuesta.status_code == 200
    items = respuesta.json()
    assert [(i["estado_anterior"], i["estado_nuevo"]) for i in items] == [
        ("Abierta", "Pre-ingreso"),
        ("Pre-ingreso", "Suspendida"),
        ("Suspendida", "Abierta"),
    ]
    assert items[1]["motivo_categoria"] == "otros" and items[1]["motivo_descripcion"] == "Detalle"
    assert all(i["usuario_id"] == str(reclutador.id) and i["usuario_nombre"] == "Rita Recruiter" for i in items)


def test_si_falla_el_historial_tampoco_cambia_el_estado(db_session, empresa, reclutador, busqueda, monkeypatch):
    from backend.modules.recruiting.schemas import OportunidadUpdate
    from backend.modules.recruiting.services import OportunidadService

    b = busqueda(empresa)

    def falla(*args, **kwargs):
        raise RuntimeError("falla el historial")

    monkeypatch.setattr(estados_busqueda_services, "HistorialEstadoBusqueda", falla)

    with pytest.raises(RuntimeError):
        OportunidadService.update(
            db_session,
            empresa.id,
            b.id,
            OportunidadUpdate(estado="Cancelada", motivo_categoria="otros", motivo_descripcion="Se cambia junto"),
            usuario=reclutador.email,
            current_user=reclutador,
        )

    db_session.expire_all()
    assert db_session.get(Solicitud, b.id).estado == "Abierta"
    assert db_session.query(HistorialEstadoBusqueda).filter_by(oportunidad_id=b.id).count() == 0


def test_si_falla_el_alta_del_historial_no_se_crea_la_busqueda(db_session, empresa, reclutador, monkeypatch):
    from backend.modules.recruiting.schemas import OportunidadCreate
    from backend.modules.recruiting.services import OportunidadService

    def falla(*args, **kwargs):
        raise RuntimeError("falla el historial")

    monkeypatch.setattr(estados_busqueda_services, "HistorialEstadoBusqueda", falla)

    with pytest.raises(RuntimeError):
        OportunidadService.create(
            db_session, empresa.id, OportunidadCreate(cliente="ACME", titulo="No debe quedar"), "x", reclutador
        )

    db_session.expire_all()
    assert db_session.query(Solicitud).filter_by(titulo="No debe quedar").count() == 0


def test_el_historial_de_estados_no_se_ve_de_otra_empresa_ni_por_el_externo(
    client, empresa, headers, busqueda, externo, usuario_con_grupo, data_factory
):
    b = busqueda(empresa, externo=externo)
    otra_empresa = data_factory.empresa()
    ajeno = usuario_con_grupo("Recruiting", empresa_del_usuario=otra_empresa)

    de_otra_empresa = client.get(f"{URL}/{b.id}/historial-estados", headers=auth_headers(ajeno, otra_empresa))
    del_externo = client.get(f"{URL}/{b.id}/historial-estados", headers=auth_headers(externo, empresa))

    assert de_otra_empresa.status_code == 404
    assert del_externo.status_code == 403


def test_el_externo_no_cancela_una_busqueda(client, empresa, busqueda, externo):
    b = busqueda(empresa, externo=externo)

    respuesta = client.put(
        f"{URL}/{b.id}",
        json={"estado": "Cancelada", "motivo_categoria": "otros"},
        headers=auth_headers(externo, empresa),
    )

    assert respuesta.status_code == 403


def test_una_busqueda_ganada_no_cambia_de_estado(client, db_session, empresa, headers, busqueda):
    b = busqueda(empresa, estado="Ganada")

    respuesta = cambiar_estado(client, b, headers, "Abierta")

    assert respuesta.status_code == 409
    assert movimientos(db_session, b) == []


# --- Llegar a Ingreso no es incorporarse --------------------------------------------------------------------------------------


def test_llegar_a_ingreso_no_confirma_la_incorporacion_ni_cierra_la_busqueda(client, db_session, empresa, headers, busqueda, postulacion):
    b = busqueda(empresa)
    g = postulacion(b, etapa="Examen Médico Preocupacional")
    # Un candidato nuevo sumado directo a Ingreso (antes cerraba la búsqueda) y otro que llega moviéndose
    nuevo = Candidato(empresa_id=empresa.id, nombre="Luz", apellido="Gomez", email="luz@example.com", estado="Activo")
    db_session.add(nuevo)
    db_session.commit()
    directo = client.post(f"{URL}/{b.id}/candidatos", json={"candidato_id": str(nuevo.id), "etapa": "Ingreso"}, headers=headers)
    assert directo.status_code == 201
    movido = client.put(
        f"{URL}/{b.id}/candidatos/{g.candidato_id}/etapa", json={"etapa_actual": "Ingreso"}, headers=headers
    )
    assert movido.status_code == 200 and movido.json()["etapa_actual"] == "Ingreso"

    db_session.expire_all()
    assert db_session.get(Solicitud, b.id).estado == "Abierta"
    assert db_session.query(GestionBusqueda).filter(
        GestionBusqueda.oportunidad_id == b.id, GestionBusqueda.fecha_incorporacion.isnot(None)
    ).count() == 0
    estado = client.get(url_incorporacion(g), headers=headers).json()
    assert (estado["confirmada"], estado["confirmable"], estado["vacantes_cubiertas"]) == (False, True, 0)


# --- Confirmar y corregir la incorporación ------------------------------------------------------------------------------------


def test_confirmar_guarda_la_fecha_quien_y_cuando_y_la_auditoria_en_una_transaccion(
    client, db_session, empresa, headers, reclutador, busqueda, postulacion
):
    b = busqueda(empresa, vacantes=2)
    g = postulacion(b)

    respuesta = confirmar(client, g, headers, "2026-12-10", motivo="Firmo contrato")

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert (cuerpo["confirmada"], cuerpo["fecha_incorporacion"], cuerpo["ingreso_confirmado_por_id"]) == (
        True,
        "2026-12-10",
        str(reclutador.id),
    )
    assert cuerpo["ingreso_confirmado_por"] == "Rita Recruiter" and cuerpo["ingreso_confirmado_at"] is not None
    assert (cuerpo["vacantes"], cuerpo["vacantes_cubiertas"], cuerpo["vacantes_pendientes"]) == (2, 1, 1)
    db_session.expire_all()
    guardada = db_session.get(GestionBusqueda, g.id)
    assert guardada.fecha_incorporacion == date(2026, 12, 10)
    assert guardada.ingreso_confirmado_por_id == reclutador.id and guardada.ingreso_confirmado_at is not None
    assert guardada.fecha_incorporacion_actualizada_at is None
    [fila] = auditoria(db_session, g)
    assert (fila.fecha_anterior, fila.fecha_nueva, fila.usuario_id, fila.motivo, fila.empresa_id) == (
        None,
        date(2026, 12, 10),
        reclutador.id,
        "Firmo contrato",
        empresa.id,
    )


def test_confirmar_dos_veces_la_misma_postulacion_no_duplica(client, db_session, empresa, headers, busqueda, postulacion):
    b = busqueda(empresa, vacantes=3)
    g = postulacion(b)
    assert confirmar(client, g, headers).status_code == 201

    repetida = confirmar(client, g, headers, "2026-12-11")

    assert repetida.status_code == 409 and "ya está confirmada" in repetida.json()["detail"]
    assert len(auditoria(db_session, g)) == 1
    assert db_session.get(GestionBusqueda, g.id).fecha_incorporacion == date(2026, 12, 10)


def test_solo_se_confirma_a_quien_llego_a_ingreso(client, db_session, empresa, headers, busqueda, postulacion):
    b = busqueda(empresa)
    g = postulacion(b, etapa="Entrevista Cliente")

    respuesta = confirmar(client, g, headers)

    assert respuesta.status_code == 409 and "Ingreso" in respuesta.json()["detail"]
    assert auditoria(db_session, g) == []


@pytest.mark.parametrize(
    "fecha, texto",
    [("2026-12-16", "futura"), ("2026-10-31", "anterior a la apertura")],
)
def test_la_fecha_de_incorporacion_debe_ser_valida(client, db_session, empresa, headers, busqueda, postulacion, fecha, texto):
    g = postulacion(busqueda(empresa))

    respuesta = confirmar(client, g, headers, fecha)

    assert respuesta.status_code == 400 and texto in respuesta.json()["detail"]
    assert auditoria(db_session, g) == []


def test_no_se_confirma_a_alguien_sin_postulacion_ni_en_blacklist_ni_con_la_busqueda_cancelada(
    client, db_session, empresa, headers, busqueda, postulacion
):
    b = busqueda(empresa)
    sin_postulacion = Candidato(empresa_id=empresa.id, nombre="A", apellido="B", email="ab@example.com", estado="Activo")
    db_session.add(sin_postulacion)
    db_session.commit()
    ausente = client.post(
        f"{URL}/{b.id}/candidatos/{sin_postulacion.id}/incorporacion", json={"fecha_incorporacion": "2026-12-10"}, headers=headers
    )
    en_blacklist = confirmar(client, postulacion(b, blacklist=True), headers)
    cancelada = busqueda(empresa, estado="Cancelada")
    de_cancelada = confirmar(client, postulacion(cancelada), headers)

    assert ausente.status_code == 404
    assert en_blacklist.status_code == 409 and "Blacklist" in en_blacklist.json()["detail"]
    assert de_cancelada.status_code == 409 and "Cancelada" in de_cancelada.json()["detail"]


def test_corregir_conserva_la_confirmacion_original_y_agrega_una_fila_de_auditoria(
    client, db_session, empresa, headers, reclutador, usuario_con_grupo, busqueda, postulacion
):
    b = busqueda(empresa, vacantes=2)
    g = postulacion(b)
    confirmado = confirmar(client, g, headers, "2026-12-10").json()
    otra = usuario_con_grupo("Recruiting", nombre="Olga")

    respuesta = corregir(client, g, auth_headers(otra, empresa), "2026-12-12", "Se ajusto la fecha de alta")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["fecha_incorporacion"] == "2026-12-12"
    # quién y cuándo confirmó no cambian; se registra quién y cuándo corrigió
    assert cuerpo["ingreso_confirmado_por_id"] == str(reclutador.id)
    assert cuerpo["ingreso_confirmado_at"] == confirmado["ingreso_confirmado_at"]
    assert cuerpo["fecha_incorporacion_actualizada_por_id"] == str(otra.id)
    assert cuerpo["fecha_incorporacion_actualizada_por"] == "Olga Recruiter"
    assert cuerpo["fecha_incorporacion_actualizada_at"] is not None
    assert (cuerpo["vacantes_cubiertas"], cuerpo["vacantes_pendientes"]) == (1, 1)
    primera, segunda = auditoria(db_session, g)
    assert (primera.fecha_anterior, primera.fecha_nueva, primera.usuario_id) == (None, date(2026, 12, 10), reclutador.id)
    assert (segunda.fecha_anterior, segunda.fecha_nueva, segunda.usuario_id, segunda.motivo) == (
        date(2026, 12, 10),
        date(2026, 12, 12),
        otra.id,
        "Se ajusto la fecha de alta",
    )
    assert [h["fecha_nueva"] for h in client.get(url_incorporacion(g), headers=headers).json()["historial"]] == [
        "2026-12-10",
        "2026-12-12",
    ]


def test_corregir_pide_motivo_y_una_fecha_distinta_y_una_incorporacion_confirmada(
    client, db_session, empresa, headers, busqueda, postulacion
):
    g = postulacion(busqueda(empresa, vacantes=2))
    sin_confirmar = corregir(client, g, headers)
    assert confirmar(client, g, headers, "2026-12-10").status_code == 201

    sin_motivo = client.put(url_incorporacion(g), json={"fecha_incorporacion": "2026-12-12", "motivo": "  "}, headers=headers)
    misma = corregir(client, g, headers, "2026-12-10")
    futura = corregir(client, g, headers, "2026-12-30")

    assert sin_confirmar.status_code == 409
    assert sin_motivo.status_code == 422
    assert misma.status_code == 400 and futura.status_code == 400
    assert len(auditoria(db_session, g)) == 1


def test_se_puede_corregir_la_fecha_aunque_la_busqueda_ya_este_ganada(client, db_session, empresa, headers, busqueda, postulacion):
    b = busqueda(empresa)
    g = postulacion(b)
    assert confirmar(client, g, headers).json()["busqueda_cerrada_por_esta_operacion"] is True

    respuesta = corregir(client, g, headers, "2026-12-11")

    assert respuesta.status_code == 200 and respuesta.json()["busqueda_estado"] == "Ganada"


# --- Varias vacantes ------------------------------------------------------------------------------------------------------------


def test_una_busqueda_de_tres_vacantes_se_cierra_recien_con_la_tercera_incorporacion(
    client, db_session, empresa, headers, reclutador, busqueda, postulacion
):
    b = busqueda(empresa, vacantes=3)
    personas = [postulacion(b) for _ in range(4)]  # cuatro en Ingreso para una búsqueda de tres vacantes

    primera = confirmar(client, personas[0], headers, "2026-12-01").json()
    assert (primera["busqueda_estado"], primera["vacantes_cubiertas"], primera["vacantes_pendientes"]) == ("Abierta", 1, 2)
    assert primera["busqueda_cerrada_por_esta_operacion"] is False
    segunda = confirmar(client, personas[1], headers, "2026-12-02").json()
    assert (segunda["busqueda_estado"], segunda["vacantes_cubiertas"]) == ("Abierta", 2)
    assert movimientos(db_session, b) == []

    tercera = confirmar(client, personas[2], headers, "2026-12-03").json()

    assert (tercera["busqueda_estado"], tercera["vacantes_cubiertas"], tercera["vacantes_pendientes"]) == ("Ganada", 3, 0)
    assert tercera["busqueda_cerrada_por_esta_operacion"] is True
    [cierre] = movimientos(db_session, b)
    assert (cierre.estado_anterior, cierre.estado_nuevo, cierre.usuario_id) == ("Abierta", "Ganada", reclutador.id)
    assert cierre.motivo_categoria is None and "3 de 3" in cierre.motivo_descripcion
    ficha = client.get(f"{URL}/{b.id}", headers=headers).json()
    assert (ficha["estado"], ficha["cierre"], ficha["vacantes_cubiertas"], ficha["vacantes_pendientes"]) == (
        "Ganada",
        "vacantes_cubiertas",
        3,
        0,
    )

    cuarta = confirmar(client, personas[3], headers, "2026-12-04")
    assert cuarta.status_code == 409 and "todas sus vacantes" in cuarta.json()["detail"]
    assert len(auditoria(db_session, personas[3])) == 0
    historial = client.get(f"{URL}/{b.id}/historial-estados", headers=headers).json()
    assert [(i["estado_nuevo"], i["cierre"]) for i in historial] == [("Ganada", "vacantes_cubiertas")]


def test_cada_postulacion_cuenta_una_sola_vez_y_no_se_cuenta_a_quien_no_confirmo(client, db_session, empresa, headers, busqueda, postulacion):
    b = busqueda(empresa, vacantes=2)
    confirmada, sin_confirmar = postulacion(b), postulacion(b)
    confirmar(client, confirmada, headers)
    confirmar(client, confirmada, headers)  # repetida: 409

    assert EstadoBusquedaService.vacantes_cubiertas(db_session, empresa.id, [b.id])[b.id] == 1
    assert client.get(url_incorporacion(sin_confirmar), headers=headers).json()["confirmable"] is True


def test_el_cierre_anticipado_pide_categoria_y_una_incorporacion_y_se_distingue_del_cierre_por_vacantes(
    client, db_session, empresa, headers, reclutador, busqueda, postulacion
):
    b = busqueda(empresa, vacantes=3)
    pendiente = postulacion(b)
    sin_ninguna = cambiar_estado(client, b, headers, "Ganada", "decision_cliente")
    assert rechazo_sin_incorporaciones(sin_ninguna)
    assert confirmar(client, postulacion(b), headers).status_code == 201

    sin_motivo = cambiar_estado(client, b, headers, "Ganada")
    cerrada = cambiar_estado(client, b, headers, "Ganada", "decision_cliente", "El cliente cubrio el resto con personal propio")

    assert sin_motivo.status_code == 400 and "categoría" in sin_motivo.json()["detail"]
    assert cerrada.status_code == 200
    cuerpo = cerrada.json()
    assert (cuerpo["estado"], cuerpo["cierre"], cuerpo["vacantes_cubiertas"], cuerpo["vacantes_pendientes"]) == (
        "Ganada",
        "anticipado",
        1,
        2,
    )
    [cierre] = movimientos(db_session, b)
    assert (cierre.estado_nuevo, cierre.motivo_categoria, cierre.usuario_id) == ("Ganada", "decision_cliente", reclutador.id)
    historial = client.get(f"{URL}/{b.id}/historial-estados", headers=headers).json()
    assert historial[-1]["cierre"] == "anticipado"
    # cerrada: ya no se confirman más incorporaciones
    assert confirmar(client, pendiente, headers).status_code == 409


def rechazo_sin_incorporaciones(respuesta) -> bool:
    return respuesta.status_code == 400 and "sin incorporaciones" in respuesta.json()["detail"]


def test_no_se_bajan_las_vacantes_por_debajo_de_las_confirmadas_y_bajarlas_hasta_ellas_cierra(
    client, db_session, empresa, headers, busqueda, postulacion
):
    b = busqueda(empresa, vacantes=3)
    for _ in range(2):
        assert confirmar(client, postulacion(b), headers).status_code == 201

    de_menos = client.put(f"{URL}/{b.id}", json={"vacantes": 1}, headers=headers)
    hasta_las_cubiertas = client.put(f"{URL}/{b.id}", json={"vacantes": 2}, headers=headers)

    assert de_menos.status_code == 400
    assert (hasta_las_cubiertas.status_code, hasta_las_cubiertas.json()["estado"]) == (200, "Ganada")
    [cierre] = movimientos(db_session, b)
    assert cierre.estado_nuevo == "Ganada" and cierre.motivo_categoria is None


def test_quien_ocupa_una_vacante_no_se_descarta_ni_se_desvincula_ni_se_rechaza(client, db_session, empresa, headers, busqueda, postulacion):
    b = busqueda(empresa, vacantes=2)
    g = postulacion(b)
    assert confirmar(client, g, headers).status_code == 201

    descartado = client.put(
        f"{URL}/{b.id}/candidatos/{g.candidato_id}/etapa",
        json={"etapa_actual": "Descartados", "motivo_descarte": "Otro"},
        headers=headers,
    )
    desvinculado = client.delete(f"{URL}/{b.id}/candidatos/{g.candidato_id}", headers=headers)
    postulacion_id = db_session.query(Postulacion.id).filter_by(candidato_id=g.candidato_id).scalar()
    rechazado = client.post(
        f"/api/v1/recruiting/postulaciones/{postulacion_id}/rechazar", json={"motivo_rechazo": "Otro"}, headers=headers
    )

    assert descartado.status_code == 409 and "incorporación confirmada" in descartado.json()["detail"]
    assert desvinculado.status_code == 409 and rechazado.status_code == 409
    db_session.expire_all()
    assert db_session.get(GestionBusqueda, g.id).etapa_actual == "Ingreso"
    # La desvinculación rechazada no dejó nada a medias: la postulación sigue vigente
    assert db_session.get(Postulacion, postulacion_id).deleted_at is None


# --- Seguridad --------------------------------------------------------------------------------------------------------------------


def test_el_externo_y_quien_no_tiene_pipeline_no_operan_la_incorporacion(
    client, db_session, empresa, busqueda, postulacion, externo, usuario_con_grupo
):
    b = busqueda(empresa, externo=externo)
    g = postulacion(b)
    sin_pipeline = usuario_con_grupo("Sin pipeline", permisos=["recruiting", "recruiting.oportunidades"])

    for usuario in (externo, sin_pipeline):
        cabeceras = auth_headers(usuario, empresa)
        assert confirmar(client, g, cabeceras).status_code == 403
        assert corregir(client, g, cabeceras).status_code == 403
        assert client.get(url_incorporacion(g), headers=cabeceras).status_code == 403
    assert auditoria(db_session, g) == []


def test_una_empresa_no_opera_las_incorporaciones_de_otra(client, db_session, data_factory, empresa, busqueda, postulacion, usuario_con_grupo):
    g = postulacion(busqueda(empresa))
    otra_empresa = data_factory.empresa()
    ajeno = usuario_con_grupo("Recruiting", empresa_del_usuario=otra_empresa)
    cabeceras = auth_headers(ajeno, otra_empresa)

    assert confirmar(client, g, cabeceras).status_code == 404
    assert corregir(client, g, cabeceras).status_code == 404
    assert client.get(url_incorporacion(g), headers=cabeceras).status_code == 404
    assert auditoria(db_session, g) == []


def test_el_externo_no_ve_la_incorporacion_en_el_listado_de_candidatos(client, db_session, empresa, headers, busqueda, postulacion, externo):
    b = busqueda(empresa, externo=externo)
    g = postulacion(b)
    assert confirmar(client, g, headers).status_code == 201

    interno = client.get(f"{URL}/{b.id}/candidatos", headers=headers).json()
    del_externo = client.get(f"{URL}/{b.id}/candidatos", headers=auth_headers(externo, empresa)).json()

    assert interno[0]["fecha_incorporacion"] == "2026-12-10"
    assert del_externo[0]["fecha_incorporacion"] is None and del_externo[0]["ingreso_confirmado_at"] is None


def test_los_permisos_del_pipeline_incluyen_confirmar_incorporacion(client, empresa, headers, externo):
    assert client.get("/api/v1/recruiting/pipeline-permisos", headers=headers).json()["puede_confirmar_incorporacion"] is True
    assert (
        client.get("/api/v1/recruiting/pipeline-permisos", headers=auth_headers(externo, empresa)).json()[
            "puede_confirmar_incorporacion"
        ]
        is False
    )


def test_la_limpieza_de_datos_borra_tambien_los_historiales_nuevos():
    """El orden de borrado de la limpieza incluye las tablas nuevas (dependientes primero), si no fallaría por sus claves foráneas."""
    import inspect

    from backend.modules.recruiting.parametros_services import LimpiezaRecruitingService

    fuente = inspect.getsource(LimpiezaRecruitingService)
    for tabla in (
        "recruiting_historial_incorporaciones",
        "recruiting_historial_estados_busqueda",
        "recruiting_ofertas",
    ):
        assert tabla in fuente
    assert fuente.index("recruiting_historial_incorporaciones") < fuente.index('"recruiting_gestionBusqueda"')
    assert fuente.index("recruiting_historial_estados_busqueda") < fuente.index('"recruiting_oportunidades"')


# --- Concurrencia (sesiones y transacciones reales, no la de la prueba) -----------------------------------------------------------


def test_confirmaciones_simultaneas_no_superan_las_vacantes(monkeypatch):
    """Cuatro personas en Ingreso, dos vacantes y cuatro pedidos a la vez desde sesiones distintas: pasan exactamente dos, el
    resto recibe 409, la búsqueda queda Ganada una sola vez y no hay más incorporaciones que vacantes."""
    from sqlalchemy import delete

    from backend.modules.empresa.models import Empresa
    from backend.tests.factories import CoreDataFactory

    fabrica = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    armado = fabrica()
    empresa = usuario = None
    ids_personas: list[uuid.UUID] = []
    try:
        datos = CoreDataFactory(armado)
        empresa = datos.empresa()
        usuario = datos.usuario(rol="admin")
        datos.asignar_empresa(usuario, empresa)
        busqueda = Solicitud(
            empresa_id=empresa.id, cliente="ACME", titulo="Concurrencia", estado="Abierta", vacantes=2, fecha_creacion=APERTURA
        )
        armado.add(busqueda)
        armado.flush()
        for i in range(4):
            persona = Candidato(
                empresa_id=empresa.id, nombre=f"P{i}", apellido="C", email=f"{uuid.uuid4().hex}@example.com", estado="Activo"
            )
            armado.add(persona)
            armado.flush()
            ids_personas.append(persona.id)
            armado.add(
                GestionBusqueda(
                    empresa_id=empresa.id,
                    oportunidad_id=busqueda.id,
                    candidato_id=persona.id,
                    etapa_actual="Ingreso",
                    estado="Ingreso confirmado",
                )
            )
        armado.commit()
        empresa_id, usuario_id, busqueda_id = empresa.id, usuario.id, busqueda.id

        barrera = threading.Barrier(4)
        resultados: list[object] = [None] * 4

        def confirmar_persona(indice: int) -> None:
            sesion = fabrica()
            try:
                actual = sesion.get(Usuario, usuario_id)
                barrera.wait()
                try:
                    IncorporacionService.confirmar(
                        sesion,
                        empresa_id,
                        busqueda_id,
                        ids_personas[indice],
                        IncorporacionConfirmar(fecha_incorporacion=date(2026, 12, 10)),
                        actual,
                    )
                    resultados[indice] = 201
                except Exception as e:  # noqa: BLE001 - se clasifica abajo
                    resultados[indice] = getattr(e, "status_code", repr(e))
            finally:
                sesion.close()

        hilos = [threading.Thread(target=confirmar_persona, args=(i,)) for i in range(4)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()

        assert sorted(resultados) == [201, 201, 409, 409], resultados
        verificacion = fabrica()
        try:
            assert EstadoBusquedaService.vacantes_cubiertas(verificacion, empresa_id, [busqueda_id])[busqueda_id] == 2
            assert verificacion.get(Solicitud, busqueda_id).estado == "Ganada"
            cierres = (
                verificacion.query(HistorialEstadoBusqueda)
                .filter_by(oportunidad_id=busqueda_id, estado_nuevo="Ganada")
                .count()
            )
            assert cierres == 1
            assert verificacion.query(HistorialIncorporacion).filter_by(empresa_id=empresa_id).count() == 2
        finally:
            verificacion.close()
    finally:
        armado.rollback()
        if empresa is not None:
            armado.execute(delete(HistorialIncorporacion).where(HistorialIncorporacion.empresa_id == empresa.id))
            armado.execute(delete(HistorialEstadoBusqueda).where(HistorialEstadoBusqueda.empresa_id == empresa.id))
            armado.execute(delete(GestionBusqueda).where(GestionBusqueda.empresa_id == empresa.id))
            armado.execute(delete(Candidato).where(Candidato.empresa_id == empresa.id))
            armado.execute(delete(Solicitud).where(Solicitud.empresa_id == empresa.id))
            if usuario is not None:
                armado.execute(delete(core_usuario_empresa).where(core_usuario_empresa.c.usuario_id == usuario.id))
                armado.execute(delete(Usuario).where(Usuario.id == usuario.id))
            armado.execute(delete(Empresa).where(Empresa.id == empresa.id))
            armado.commit()
        armado.close()


def test_dos_clics_simultaneos_sobre_la_misma_postulacion_confirman_una_sola_vez():
    """Doble clic: dos pedidos a la vez para la misma persona. Uno confirma, el otro recibe 409 y la auditoría tiene una fila."""
    from sqlalchemy import delete

    from backend.modules.empresa.models import Empresa
    from backend.tests.factories import CoreDataFactory

    fabrica = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    armado = fabrica()
    empresa = usuario = None
    try:
        datos = CoreDataFactory(armado)
        empresa = datos.empresa()
        usuario = datos.usuario(rol="admin")
        datos.asignar_empresa(usuario, empresa)
        busqueda = Solicitud(
            empresa_id=empresa.id, cliente="ACME", titulo="Doble clic", estado="Abierta", vacantes=3, fecha_creacion=APERTURA
        )
        armado.add(busqueda)
        armado.flush()
        persona = Candidato(empresa_id=empresa.id, nombre="P", apellido="C", email=f"{uuid.uuid4().hex}@example.com", estado="Activo")
        armado.add(persona)
        armado.flush()
        armado.add(
            GestionBusqueda(
                empresa_id=empresa.id,
                oportunidad_id=busqueda.id,
                candidato_id=persona.id,
                etapa_actual="Ingreso",
                estado="Ingreso confirmado",
            )
        )
        armado.commit()
        empresa_id, usuario_id, busqueda_id, persona_id = empresa.id, usuario.id, busqueda.id, persona.id

        barrera = threading.Barrier(2)
        resultados: list[object] = [None] * 2

        def clic(indice: int) -> None:
            sesion = fabrica()
            try:
                actual = sesion.get(Usuario, usuario_id)
                barrera.wait()
                try:
                    IncorporacionService.confirmar(
                        sesion,
                        empresa_id,
                        busqueda_id,
                        persona_id,
                        IncorporacionConfirmar(fecha_incorporacion=date(2026, 12, 10)),
                        actual,
                    )
                    resultados[indice] = 201
                except Exception as e:  # noqa: BLE001
                    resultados[indice] = getattr(e, "status_code", repr(e))
            finally:
                sesion.close()

        hilos = [threading.Thread(target=clic, args=(i,)) for i in range(2)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()

        assert sorted(resultados) == [201, 409], resultados
        verificacion = fabrica()
        try:
            assert verificacion.query(HistorialIncorporacion).filter_by(empresa_id=empresa_id).count() == 1
            assert EstadoBusquedaService.vacantes_cubiertas(verificacion, empresa_id, [busqueda_id])[busqueda_id] == 1
        finally:
            verificacion.close()
    finally:
        armado.rollback()
        if empresa is not None:
            armado.execute(delete(HistorialIncorporacion).where(HistorialIncorporacion.empresa_id == empresa.id))
            armado.execute(delete(HistorialEstadoBusqueda).where(HistorialEstadoBusqueda.empresa_id == empresa.id))
            armado.execute(delete(GestionBusqueda).where(GestionBusqueda.empresa_id == empresa.id))
            armado.execute(delete(Candidato).where(Candidato.empresa_id == empresa.id))
            armado.execute(delete(Solicitud).where(Solicitud.empresa_id == empresa.id))
            if usuario is not None:
                armado.execute(delete(core_usuario_empresa).where(core_usuario_empresa.c.usuario_id == usuario.id))
                armado.execute(delete(Usuario).where(Usuario.id == usuario.id))
            armado.execute(delete(Empresa).where(Empresa.id == empresa.id))
            armado.commit()
        armado.close()
