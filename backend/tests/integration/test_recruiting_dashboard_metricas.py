"""Métricas del Dashboard de Recruiting (GET /api/v1/recruiting/dashboard/metricas): acceso por perfil, el dashboard
según el rol de Dicsys Core (Administrador: Manager Dashboard; Usuario: Dashboard normal), multitenancy y alcance, y
los cálculos de tiempo de cierre, embudo, aceptación de ofertas y cancelación con sus filtros de período, área y
seniority."""

import uuid
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import event

from backend.database import engine
from backend.modules.nomina.models import Departamento
from backend.modules.recruiting import metricas_dashboard
from backend.modules.recruiting.metricas_dashboard import MetricasDashboardService
from backend.modules.recruiting.models import (
    Candidato,
    GestionBusqueda,
    HistorialPipeline,
    Oferta,
    RecruitingNivelSeniority,
    Solicitud,
)
from backend.modules.recruiting.schemas import RecruitingMetricasFiltros
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

URL = "/api/v1/recruiting/dashboard/metricas"
PERMISOS = ["recruiting", "recruiting.dashboard"]
HOY = date(2026, 11, 26)
NOVIEMBRE = datetime(2026, 11, 5, 12, 0, 0)
OCTUBRE = datetime(2026, 10, 5, 12, 0, 0)
FLUJO = (
    "Candidato",
    "Screening",
    "Entrevista RRHH",
    "Entrevista Líder Dicsys",
    "Validación Administración",
    "Entrevista Cliente",
    "Oferta",
    "Examen Médico Preocupacional",
    "Ingreso",
)


class Datos:
    """Búsquedas, postulaciones y movimientos del Pipeline con fechas controladas."""

    def __init__(self, session, empresa):
        self.session = session
        self.empresa = empresa

    def _guardar(self, objeto):
        self.session.add(objeto)
        self.session.flush()
        return objeto

    def busqueda(
        self,
        *,
        abierta=date(2026, 11, 2),
        estado="Abierta",
        area="Operaciones / IT",
        seniority="Senior",
        externo=None,
        empresa=None,
    ):
        return self._guardar(
            Solicitud(
                empresa_id=(empresa or self.empresa).id,
                cliente="ACME",
                titulo=f"Busqueda {uuid.uuid4().hex[:8]}",
                estado=estado,
                fecha_creacion=abierta,
                area=area,
                seniority=seniority,
                externo_id=externo.id if externo else None,
            )
        )

    def departamento(self, nombre, *, empresa=None, borrado=False):
        """Un área del combo: departamento de Nómina (nomina_departamentos) de la empresa."""
        return self._guardar(
            Departamento(
                empresa_id=(empresa or self.empresa).id,
                nombre=nombre,
                deleted_at=datetime(2026, 1, 1) if borrado else None,
            )
        )

    def candidato(self, empresa_id=None):
        return self._guardar(
            Candidato(
                empresa_id=empresa_id or self.empresa.id,
                nombre="Ana",
                apellido="Perez",
                email=f"{uuid.uuid4().hex}@example.com",
            )
        )

    def postulacion(
        self, busqueda, candidato=None, *, creada=NOVIEMBRE, etapa="Candidato", estado="En proceso", borrada=False
    ):
        candidato = candidato or self.candidato(busqueda.empresa_id)
        return self._guardar(
            GestionBusqueda(
                empresa_id=busqueda.empresa_id,
                oportunidad_id=busqueda.id,
                candidato_id=candidato.id,
                etapa_actual=etapa,
                estado=estado,
                created_at=creada,
                deleted_at=creada if borrada else None,
                activo=not borrada,
            )
        )

    def movimientos(self, postulacion, *etapas, desde=None):
        """Un movimiento por etapa, encadenados (la anterior de cada uno es la del movimiento previo), un día después
        de la postulación cada uno."""
        momento = desde or postulacion.created_at
        anterior = "Candidato"
        for etapa in etapas:
            momento += timedelta(days=1)
            self._guardar(
                HistorialPipeline(
                    empresa_id=postulacion.empresa_id,
                    oportunidad_id=postulacion.oportunidad_id,
                    candidato_id=postulacion.candidato_id,
                    etapa_anterior=anterior,
                    etapa_nueva=etapa,
                    created_at=momento,
                )
            )
            anterior = etapa

    def oferta(self, postulacion, *, estado="Pendiente", envio=date(2026, 12, 10), respuesta=None, borrada=False):
        """Una oferta registrada de la postulación (las respondidas llevan su fecha de respuesta)."""
        if estado != "Pendiente" and respuesta is None:
            respuesta = envio + timedelta(days=2)
        return self._guardar(
            Oferta(
                empresa_id=postulacion.empresa_id,
                oportunidad_id=postulacion.oportunidad_id,
                candidato_id=postulacion.candidato_id,
                fecha_envio=envio,
                estado=estado,
                fecha_respuesta=respuesta,
                deleted_at=datetime(2026, 12, 11) if borrada else None,
            )
        )

    def ingreso(self, busqueda, cuando):
        """El pase a Ingreso que cierra la búsqueda, con su postulación."""
        postulacion = self.postulacion(
            busqueda, creada=cuando - timedelta(days=1), etapa="Ingreso", estado="Ingreso confirmado"
        )
        self._guardar(
            HistorialPipeline(
                empresa_id=busqueda.empresa_id,
                oportunidad_id=busqueda.id,
                candidato_id=postulacion.candidato_id,
                etapa_anterior="Examen Médico Preocupacional",
                etapa_nueva="Ingreso",
                created_at=cuando,
            )
        )
        return postulacion


@pytest.fixture
def empresa(data_factory):
    return data_factory.empresa()


@pytest.fixture
def datos(db_session, empresa):
    return Datos(db_session, empresa)


@pytest.fixture
def usuario_con_grupo(data_factory, empresa):
    def crear(nombre_grupo="Reclutadores Test", permisos=PERMISOS, en_empresa=None):
        en_empresa = en_empresa or empresa
        usuario = data_factory.usuario()
        grupo = data_factory.grupo(
            nombre=f"{nombre_grupo} {uuid.uuid4().hex[:6]}" if nombre_grupo != "EXTERNOS" else nombre_grupo
        )
        data_factory.asignar_empresa(usuario, en_empresa)
        data_factory.asignar_grupo(usuario, grupo, en_empresa)
        data_factory.permisos(grupo, permisos)
        return usuario

    return crear


@pytest.fixture
def admin(data_factory, empresa):
    """Un usuario con rol Administrador (cualquier email): ve el Manager Dashboard."""
    usuario = data_factory.usuario(rol="admin")
    data_factory.asignar_empresa(usuario, empresa)
    return usuario


@pytest.fixture
def catalogo_seniority(db_session):
    """Los niveles del catálogo global (los de la migración); los que falten se agregan en la transacción del test."""
    nombres = ["Trainee", "Junior", "Semi Senior", "Senior"]
    existentes = {n.nombre for n in db_session.query(RecruitingNivelSeniority).all()}
    for nombre in nombres:
        if nombre not in existentes:
            db_session.add(RecruitingNivelSeniority(nombre=nombre))
    db_session.flush()
    return [n.nombre for n in db_session.query(RecruitingNivelSeniority).order_by(RecruitingNivelSeniority.id)]


def _metricas(db_session, empresa, usuario, hoy=HOY, **filtros):
    return MetricasDashboardService.obtener(
        db_session, empresa.id, usuario, RecruitingMetricasFiltros(**filtros), hoy=hoy
    )


def _etapas(embudo):
    return {e.clave: e for e in embudo.etapas}


# --- Acceso por ítem y dashboard por rol (Administrador: Manager Dashboard; Usuario: Dashboard normal) ----------------


def test_sin_token_responde_401(client):
    assert client.get(URL).status_code == 401


def test_sin_el_item_dashboard_responde_403(client, usuario_con_grupo, empresa):
    usuario = usuario_con_grupo(permisos=["recruiting", "recruiting.candidatos"])
    respuesta = client.get(URL, headers=auth_headers(usuario, empresa))
    assert respuesta.status_code == 403
    assert respuesta.json()["detail"] == "No tenés acceso a 'dashboard'"


@pytest.mark.parametrize("grupo", ["Reclutadores", "Lideres Tecnicos", "Comercial", "EXTERNOS"])
def test_el_rol_usuario_ve_el_dashboard_normal(client, usuario_con_grupo, empresa, grupo):
    """Los grupos dan el acceso (el ítem); el rol Usuario ve el Dashboard normal, sin la sección gerencial."""
    respuesta = client.get(URL, params={"periodo": "2026-11"}, headers=auth_headers(usuario_con_grupo(grupo), empresa))
    assert respuesta.status_code == 200
    assert respuesta.json()["filtros"]["periodo"]["clave"] == "2026-11"
    assert respuesta.json()["gerencial"] is None


@pytest.mark.parametrize("email", ["admin@admin.com", "otro.admin@example.com", "nueva.cuenta@example.com"])
def test_cualquier_administrador_ve_el_manager_dashboard(client, data_factory, empresa, email):
    """Decide el rol, no la cuenta: cualquier usuario con rol Administrador, presente o futuro."""
    usuario = data_factory.usuario(rol="admin", email=email)
    data_factory.asignar_empresa(usuario, empresa)
    respuesta = client.get(URL, params={"periodo": "2026-11"}, headers=auth_headers(usuario, empresa))
    assert respuesta.status_code == 200
    assert respuesta.json()["gerencial"]["volumen"][0]["mes"] == "2026-11"
    # la sección de usuarios externos usa el análisis del Manager Dashboard (exige el mismo rol)
    assert client.get("/api/v1/recruiting/manager-dashboard", headers=auth_headers(usuario, empresa)).status_code == 200


def test_el_email_no_da_el_manager_dashboard_sin_el_rol(client, usuario_con_grupo, empresa, data_factory):
    usuario = data_factory.usuario(rol="usuario", email="admin@admin.com")
    data_factory.asignar_empresa(usuario, empresa)
    grupo = data_factory.grupo(nombre=f"Reclutadores {uuid.uuid4().hex[:6]}")
    data_factory.asignar_grupo(usuario, grupo, empresa)
    data_factory.permisos(grupo, PERMISOS)
    respuesta = client.get(URL, headers=auth_headers(usuario, empresa))
    assert respuesta.status_code == 200 and respuesta.json()["gerencial"] is None


def test_cambiar_el_rol_cambia_el_dashboard_sin_volver_a_entrar(client, db_session, usuario_con_grupo, empresa):
    """El rol se lee de la base en cada pedido: con el mismo token, pasar de Usuario a Administrador (y volver)
    cambia el dashboard que recibe."""
    usuario = usuario_con_grupo()
    cabeceras = auth_headers(usuario, empresa)

    def gerencial():
        return client.get(URL, params={"periodo": "2026-11"}, headers=cabeceras).json()["gerencial"]

    assert gerencial() is None
    usuario.rol = "admin"
    db_session.flush()
    assert gerencial() is not None
    usuario.rol = "usuario"
    db_session.flush()
    assert gerencial() is None


def test_el_contrato_declara_el_operation_id_y_la_respuesta_tipada(client):
    operacion = client.get("/openapi.json").json()["paths"][URL]["get"]
    assert operacion["operationId"] == "recruiting_dashboard_metricas"
    esquema = operacion["responses"]["200"]["content"]["application/json"]["schema"]
    assert esquema == {"$ref": "#/components/schemas/RecruitingMetricas"}
    assert {p["name"] for p in operacion["parameters"]} == {"periodo", "area", "seniority", "agrupacion"}


@pytest.mark.parametrize(
    "periodo", ["2026-13", "2026-00", "2026-T5", "26-11", "nov-26", "1999", "todos-13", "todo", "todos-00"]
)
def test_un_periodo_invalido_responde_422(client, admin, empresa, periodo):
    respuesta = client.get(URL, params={"periodo": periodo}, headers=auth_headers(admin, empresa))
    assert respuesta.status_code == 422
    assert "AAAA-MM" in respuesta.json()["detail"]


# --- Período ----------------------------------------------------------------------------------------------------------


def test_sin_periodo_usa_el_mes_actual(client, admin, empresa, monkeypatch):
    monkeypatch.setattr(metricas_dashboard, "fecha_hoy", lambda: HOY)
    periodo = client.get(URL, headers=auth_headers(admin, empresa)).json()["filtros"]["periodo"]
    assert periodo == {
        "clave": "2026-11",
        "tipo": "mes",
        "anio": 2026,
        "numero": 11,
        "etiqueta": "Noviembre de 2026",
        "desde": "2026-11-01",
        "hasta": "2026-11-30",
    }


@pytest.mark.parametrize(
    "clave,tipo,etiqueta,desde,hasta",
    [
        ("2026-T4", "trimestre", "4.º trimestre de 2026", date(2026, 10, 1), date(2026, 12, 31)),
        ("2025-t1", "trimestre", "1.º trimestre de 2025", date(2025, 1, 1), date(2025, 3, 31)),
        ("2024", "anio", "Año 2024", date(2024, 1, 1), date(2024, 12, 31)),
        ("2024-02", "mes", "Febrero de 2024", date(2024, 2, 1), date(2024, 2, 29)),
        ("todos-11", "mes", "Noviembre de todos los años", None, None),
        ("TODOS-02", "mes", "Febrero de todos los años", None, None),
        ("todos", "anio", "Todo el historial", None, None),
    ],
)
def test_periodos_concretos(db_session, empresa, admin, clave, tipo, etiqueta, desde, hasta):
    periodo = _metricas(db_session, empresa, admin, periodo=clave).filtros.periodo
    assert (periodo.tipo, periodo.etiqueta, periodo.desde, periodo.hasta) == (tipo, etiqueta, desde, hasta)


# --- 4.1 Tiempo promedio de cierre ------------------------------------------------------------------------------------


def test_promedio_de_dias_calendario_entre_apertura_y_cierre(db_session, empresa, admin, datos):
    a = datos.busqueda(abierta=date(2026, 10, 1), estado="Ganada")
    datos.ingreso(a, datetime(2026, 11, 11, 23, 30))  # 41 días
    b = datos.busqueda(abierta=date(2026, 11, 1), estado="Ganada")
    datos.ingreso(b, datetime(2026, 11, 21, 0, 5))  # 20 días

    cierre = _metricas(db_session, empresa, admin, periodo="2026-11").tiempo_cierre

    assert cierre.busquedas_cerradas == 2
    assert cierre.promedio_dias == 30.5


def test_canceladas_suspendidas_y_abiertas_no_son_cierres_exitosos(db_session, empresa, admin, datos):
    ganada = datos.busqueda(abierta=date(2026, 11, 1), estado="Ganada")
    datos.ingreso(ganada, datetime(2026, 11, 11, 12))  # 10 días
    for estado in ("Cancelada", "Suspendida", "Abierta", "Pre-ingreso"):
        # aunque tengan un pase a Ingreso registrado, no son búsquedas cerradas con éxito
        datos.ingreso(datos.busqueda(abierta=date(2026, 11, 1), estado=estado), datetime(2026, 11, 20, 12))

    cierre = _metricas(db_session, empresa, admin, periodo="2026-11").tiempo_cierre

    assert (cierre.busquedas_cerradas, cierre.promedio_dias) == (1, 10.0)


def test_el_cierre_es_el_primer_ingreso_y_la_busqueda_cuenta_una_vez(db_session, empresa, admin, datos):
    busqueda = datos.busqueda(abierta=date(2026, 11, 1), estado="Ganada")
    datos.ingreso(busqueda, datetime(2026, 11, 4, 12))
    datos.ingreso(busqueda, datetime(2026, 11, 25, 12))

    cierre = _metricas(db_session, empresa, admin, periodo="2026-11").tiempo_cierre

    assert (cierre.busquedas_cerradas, cierre.promedio_dias) == (1, 3.0)


def test_se_filtra_por_la_fecha_de_cierre(db_session, empresa, admin, datos):
    datos.ingreso(datos.busqueda(abierta=date(2026, 9, 1), estado="Ganada"), datetime(2026, 10, 31, 12))
    datos.ingreso(datos.busqueda(abierta=date(2026, 10, 25), estado="Ganada"), datetime(2026, 11, 2, 12))

    noviembre = _metricas(db_session, empresa, admin, periodo="2026-11").tiempo_cierre
    trimestre = _metricas(db_session, empresa, admin, periodo="2026-T4").tiempo_cierre

    assert (noviembre.busquedas_cerradas, noviembre.promedio_dias) == (1, 8.0)
    assert (trimestre.busquedas_cerradas, trimestre.promedio_dias) == (2, 34.0)
    # evolución por mes, sin los meses que todavía no pasaron (diciembre)
    assert [(m.mes, m.busquedas_cerradas, m.promedio_dias) for m in trimestre.evolucion] == [
        ("2026-10", 1, 60.0),
        ("2026-11", 1, 8.0),
    ]


def test_ganadas_sin_pase_a_ingreso_no_se_promedian_y_se_informan(db_session, empresa, admin, datos):
    datos.busqueda(estado="Ganada")  # cerrada a mano: no hay fecha de cierre registrada

    cierre = _metricas(db_session, empresa, admin, periodo="2026-11").tiempo_cierre

    assert cierre.busquedas_cerradas == 0 and cierre.promedio_dias is None
    assert cierre.ganadas_sin_registro_de_cierre == 1


def test_sin_cierres_en_el_periodo_es_sin_datos_y_no_cero(db_session, empresa, admin):
    cierre = _metricas(db_session, empresa, admin, periodo="2026-11").tiempo_cierre
    assert cierre.busquedas_cerradas == 0
    assert cierre.promedio_dias is None
    assert [m.promedio_dias for m in cierre.evolucion] == [None]


# --- 4.2 Embudo de conversión -----------------------------------------------------------------------------------------


def test_embudo_por_cohorte_con_historial(db_session, empresa, admin, datos):
    busqueda = datos.busqueda()
    datos.postulacion(busqueda)  # sigue en Candidato
    datos.movimientos(datos.postulacion(busqueda, etapa="Entrevista Líder Dicsys"), *FLUJO[1:4])
    ingresada = datos.postulacion(busqueda, etapa="Ingreso")
    datos.movimientos(ingresada, *FLUJO[1:])
    datos.oferta(ingresada, estado="Aceptada")  # enviada en diciembre: la cohorte sigue siendo la de noviembre
    descartada = datos.postulacion(busqueda, etapa="Descartados", estado="Descartado")
    datos.movimientos(descartada, "Screening", "Entrevista RRHH", "Descartados")

    embudo = _metricas(db_session, empresa, admin, periodo="2026-11").embudo
    etapas = _etapas(embudo)

    assert embudo.conversion_disponible and embudo.postulaciones == 4
    assert [etapas[c].cantidad for c in ("postulados", "entrevistas", "ofertas", "ingresos")] == [4, 3, 1, 1]
    assert etapas["entrevistas"].conversion_desde_anterior == 75.0
    assert etapas["ofertas"].conversion_desde_anterior == 33.3
    assert etapas["ofertas"].perdida_desde_anterior == 66.7 and etapas["ofertas"].perdidas_desde_anterior == 2
    assert etapas["ingresos"].conversion_desde_anterior == 100.0
    assert etapas["ingresos"].porcentaje_del_inicio == 25.0
    assert etapas["postulados"].conversion_desde_anterior is None
    assert embudo.mayor_caida.model_dump() == {
        "desde": "Llegaron a entrevistas",
        "hasta": "Ofertas enviadas",
        "perdida_porcentaje": 66.7,
        "perdidas": 2,
    }
    assert embudo.conversion_total == 25.0 and embudo.ingresos == 1
    assert embudo.ofertas_desglose.model_dump() == {"pendientes": 0, "aceptadas": 1, "rechazadas": 0}
    assert embudo.ofertas_historicas_sin_registro == 0 and embudo.advertencias == []
    # Una postulación de noviembre con oferta en diciembre no aparece en la cohorte de diciembre
    diciembre = _metricas(db_session, empresa, admin, periodo="2026-12").embudo
    assert diciembre.postulaciones == 0 and all(e.cantidad == 0 for e in diciembre.etapas)


def test_llegar_a_la_etapa_oferta_o_a_examen_medico_sin_oferta_registrada_no_cuenta_como_oferta(
    db_session, empresa, admin, datos
):
    busqueda = datos.busqueda()
    en_oferta = datos.postulacion(busqueda, etapa="Oferta")
    datos.movimientos(en_oferta, *FLUJO[1:7])
    salto = datos.postulacion(busqueda, etapa="Examen Médico Preocupacional")  # Entrevista Cliente → Examen Médico
    datos.movimientos(salto, *FLUJO[1:6], "Examen Médico Preocupacional")

    embudo = _metricas(db_session, empresa, admin, periodo="2026-11").embudo
    etapas = _etapas(embudo)

    assert etapas["entrevistas"].cantidad == 2 and etapas["ofertas"].cantidad == 0
    assert embudo.ofertas_historicas_sin_registro == 2
    assert any("2 de estas postulaciones llegaron a la etapa Oferta" in a for a in embudo.advertencias)


def test_varias_ofertas_de_una_postulacion_cuentan_una_sola_vez_y_el_desglose_usa_la_mas_reciente(
    db_session, empresa, admin, datos
):
    busqueda = datos.busqueda()
    ana = datos.postulacion(busqueda)
    datos.movimientos(ana, *FLUJO[1:7])
    datos.oferta(ana, estado="Rechazada", envio=date(2026, 11, 10))
    datos.oferta(ana, estado="Pendiente", envio=date(2026, 11, 20))
    borrada = datos.postulacion(busqueda)
    datos.movimientos(borrada, *FLUJO[1:7])
    datos.oferta(borrada, borrada=True)  # una oferta dada de baja no cuenta

    embudo = _metricas(db_session, empresa, admin, periodo="2026-11").embudo

    assert _etapas(embudo)["ofertas"].cantidad == 1
    assert embudo.ofertas_desglose.model_dump() == {"pendientes": 1, "aceptadas": 0, "rechazadas": 0}
    assert embudo.ofertas_historicas_sin_registro == 1


def test_mas_ingresos_que_ofertas_muestra_los_numeros_reales_con_advertencia(db_session, empresa, admin, datos):
    """Ingresos anteriores al registro de ofertas: no se fuerza el embudo a decrecer."""
    busqueda = datos.busqueda()
    ingresada = datos.postulacion(busqueda, etapa="Ingreso")
    datos.movimientos(ingresada, *FLUJO[1:])

    embudo = _metricas(db_session, empresa, admin, periodo="2026-11").embudo
    etapas = _etapas(embudo)

    assert (etapas["ofertas"].cantidad, etapas["ingresos"].cantidad) == (0, 1)
    assert etapas["ingresos"].conversion_desde_anterior is None  # sin ofertas no hay con qué dividir
    assert etapas["ingresos"].perdidas_desde_anterior is None
    assert any("«Ingresos» tiene más postulaciones que «Ofertas enviadas»" in a for a in embudo.advertencias)


def test_las_ofertas_respetan_los_filtros_y_la_empresa(db_session, empresa, admin, datos, data_factory):
    senior = datos.busqueda(seniority="Senior", area="Operaciones / IT")
    junior = datos.busqueda(seniority="Junior", area="Calidad")
    for busqueda in (senior, junior):
        p = datos.postulacion(busqueda)
        datos.movimientos(p, *FLUJO[1:7])
        datos.oferta(p)
    otra = data_factory.empresa()
    ajena = Datos(db_session, otra)
    p_ajena = ajena.postulacion(ajena.busqueda())
    ajena.movimientos(p_ajena, *FLUJO[1:7])
    ajena.oferta(p_ajena)

    todas = _etapas(_metricas(db_session, empresa, admin, periodo="2026-11").embudo)
    solo_senior = _etapas(_metricas(db_session, empresa, admin, periodo="2026-11", seniority="Senior").embudo)
    solo_calidad = _etapas(_metricas(db_session, empresa, admin, periodo="2026-11", area="Calidad").embudo)

    assert todas["ofertas"].cantidad == 2
    assert solo_senior["ofertas"].cantidad == 1 and solo_calidad["ofertas"].cantidad == 1


def test_embudo_sin_postulaciones_no_tiene_resumen_ni_advertencias(db_session, empresa, admin):
    embudo = _metricas(db_session, empresa, admin, periodo="2026-11").embudo
    assert embudo.conversion_total is None and embudo.ingresos == 0 and embudo.advertencias == []


def test_el_embudo_no_duplica_postulaciones(db_session, empresa, admin, datos):
    """Muchos movimientos por postulación y el mismo candidato en dos búsquedas: cada candidato + búsqueda es una."""
    ana = datos.candidato()
    primera = datos.postulacion(datos.busqueda(), ana, etapa="Entrevista Cliente")
    datos.movimientos(primera, *FLUJO[1:6])
    datos.movimientos(primera, "Entrevista Cliente", "Entrevista Cliente")  # movimientos repetidos
    datos.postulacion(datos.busqueda(), ana)

    etapas = _etapas(_metricas(db_session, empresa, admin, periodo="2026-11").embudo)

    assert etapas["postulados"].cantidad == 2
    assert etapas["entrevistas"].cantidad == 1


def test_quien_retrocede_o_es_descartado_sigue_contando_en_lo_que_alcanzo(db_session, empresa, admin, datos):
    busqueda = datos.busqueda()
    retrocedio = datos.postulacion(busqueda, etapa="Entrevista RRHH")
    datos.movimientos(retrocedio, *FLUJO[1:7])  # llegó a Oferta...
    datos.movimientos(retrocedio, "Descartados", "Entrevista RRHH", desde=NOVIEMBRE + timedelta(days=10))  # ...y volvió
    descartado_en_oferta = datos.postulacion(busqueda, etapa="Descartados", estado="Descartado")
    datos.movimientos(descartado_en_oferta, *FLUJO[1:7], "Descartados")
    # Las dos recibieron una oferta registrada: siguen contando aunque después volvieran atrás o las descartaran
    datos.oferta(retrocedio, estado="Rechazada")
    datos.oferta(descartado_en_oferta, estado="Rechazada")

    etapas = _etapas(_metricas(db_session, empresa, admin, periodo="2026-11").embudo)

    assert etapas["ofertas"].cantidad == 2
    assert etapas["ingresos"].cantidad == 0


def test_la_cohorte_es_la_fecha_inicial_de_la_postulacion(db_session, empresa, admin, datos):
    busqueda = datos.busqueda(abierta=date(2026, 10, 1))
    anterior = datos.postulacion(busqueda, creada=OCTUBRE, etapa="Ingreso")
    datos.movimientos(anterior, *FLUJO[1:], desde=NOVIEMBRE)  # avanzó en noviembre, pero se postuló en octubre
    datos.postulacion(busqueda)
    datos.postulacion(busqueda, borrada=True)  # quitada de la búsqueda

    noviembre = _metricas(db_session, empresa, admin, periodo="2026-11").embudo
    trimestre = _metricas(db_session, empresa, admin, periodo="2026-T4").embudo

    assert _etapas(noviembre)["postulados"].cantidad == 1 and _etapas(noviembre)["ingresos"].cantidad == 0
    assert _etapas(trimestre)["postulados"].cantidad == 2 and _etapas(trimestre)["ingresos"].cantidad == 1
    assert [(m.mes, m.postulados, m.ingresos) for m in trimestre.evolucion] == [("2026-10", 1, 1), ("2026-11", 1, 0)]


def test_sin_historial_no_se_inventan_conversiones(db_session, empresa, admin, datos):
    """Postulaciones que cambiaron de etapa sin dejar movimientos: solo se muestra dónde están hoy."""
    busqueda = datos.busqueda()
    datos.postulacion(busqueda, etapa="Oferta")
    datos.postulacion(busqueda, etapa="Entrevista RRHH")
    datos.postulacion(busqueda, etapa="Descartados", estado="Descartado")

    embudo = _metricas(db_session, empresa, admin, periodo="2026-11").embudo

    assert embudo.conversion_disponible is False and embudo.motivo_no_disponible
    assert embudo.etapas == [] and embudo.mayor_caida is None and embudo.evolucion == []
    assert embudo.postulaciones == 3 and embudo.postulaciones_sin_historial == 3
    actual = {d.etapa: d.cantidad for d in embudo.distribucion_actual}
    assert (actual["Oferta"], actual["Entrevista RRHH"], actual["Descartados"], actual["Ingreso"]) == (1, 1, 1, 0)


def test_las_postulaciones_sin_historial_quedan_fuera_de_la_conversion(db_session, empresa, admin, datos):
    busqueda = datos.busqueda()
    datos.postulacion(busqueda, etapa="Oferta")  # sin movimientos: no se sabe qué alcanzó
    datos.movimientos(datos.postulacion(busqueda, etapa="Entrevista RRHH"), "Screening", "Entrevista RRHH")
    datos.postulacion(busqueda)  # nunca se movió: confiable sin historial

    embudo = _metricas(db_session, empresa, admin, periodo="2026-11").embudo

    assert embudo.conversion_disponible and embudo.postulaciones == 3
    assert embudo.postulaciones_sin_historial == 1
    assert _etapas(embudo)["postulados"].cantidad == 2 and _etapas(embudo)["ofertas"].cantidad == 0


def test_embudo_sin_postulaciones_es_sin_datos(db_session, empresa, admin):
    embudo = _metricas(db_session, empresa, admin, periodo="2026-11").embudo
    assert embudo.postulaciones == 0 and embudo.conversion_disponible
    assert all(e.cantidad == 0 and e.porcentaje_del_inicio is None for e in embudo.etapas)
    assert all(e.conversion_desde_anterior is None for e in embudo.etapas)
    assert embudo.mayor_caida is None and embudo.distribucion_actual == []


# --- 4.3 Aceptación de ofertas ----------------------------------------------------------------------------------------


def test_la_aceptacion_de_ofertas_no_se_inventa(db_session, empresa, admin, datos):
    busqueda = datos.busqueda()
    datos.movimientos(datos.postulacion(busqueda, etapa="Examen Médico Preocupacional"), *FLUJO[1:8])

    ofertas = _metricas(db_session, empresa, admin, periodo="2026-11").aceptacion_ofertas

    # llegar a la etapa Oferta o a Examen Médico no es una oferta registrada: sin registros, no hay tasa que inventar
    assert ofertas.disponible is False
    assert ofertas.tasa is None and ofertas.ofertas_realizadas == 0 and ofertas.ofertas_aceptadas == 0
    assert "No hay ofertas enviadas" in ofertas.motivo_no_disponible and ofertas.dato_necesario


# --- 4.4 Cancelación --------------------------------------------------------------------------------------------------


def test_tasa_de_cancelacion_con_canceladas_y_suspendidas(db_session, empresa, admin, datos):
    for estado in ("Abierta", "Cancelada", "Suspendida", "Ganada", " cancelada "):
        datos.busqueda(estado=estado)
    datos.busqueda(estado="Cancelada", abierta=date(2026, 10, 31))  # se abrió en otro período

    cancelacion = _metricas(db_session, empresa, admin, periodo="2026-11").cancelacion

    assert (cancelacion.busquedas_abiertas, cancelacion.canceladas, cancelacion.suspendidas) == (5, 2, 1)
    assert cancelacion.tasa == 60.0
    assert cancelacion.historica_disponible is False and "estado actual" in cancelacion.limitacion


def test_cancelacion_cuenta_cada_busqueda_una_vez(db_session, empresa, admin, datos):
    cancelada = datos.busqueda(estado="Cancelada")
    for _ in range(3):
        datos.postulacion(cancelada)

    cancelacion = _metricas(db_session, empresa, admin, periodo="2026-11").cancelacion

    assert (cancelacion.busquedas_abiertas, cancelacion.canceladas, cancelacion.tasa) == (1, 1, 100.0)


def test_cancelacion_sin_busquedas_es_sin_datos(db_session, empresa, admin):
    cancelacion = _metricas(db_session, empresa, admin, periodo="2026-11").cancelacion
    assert cancelacion.busquedas_abiertas == 0 and cancelacion.tasa is None


# --- Filtros combinados -----------------------------------------------------------------------------------------------


def test_los_filtros_de_periodo_area_y_seniority_se_combinan(db_session, empresa, admin, datos):
    def busqueda_completa(area, seniority, abierta=date(2026, 11, 2), creada=NOVIEMBRE):
        busqueda = datos.busqueda(area=area, seniority=seniority, abierta=abierta, estado="Ganada")
        datos.ingreso(busqueda, creada + timedelta(days=3))
        return busqueda

    busqueda_completa("Operaciones / IT", "Senior")
    busqueda_completa("Operaciones / IT", "Junior")
    busqueda_completa("Administracion", "Senior")
    busqueda_completa("Operaciones / IT", "Senior", abierta=date(2026, 10, 2), creada=OCTUBRE)

    def resumen(**filtros):
        m = _metricas(db_session, empresa, admin, **filtros)
        return m.tiempo_cierre.busquedas_cerradas, m.embudo.postulaciones, m.cancelacion.busquedas_abiertas

    assert resumen(periodo="2026-11") == (3, 3, 3)
    assert resumen(periodo="2026-11", area="Operaciones / IT") == (2, 2, 2)
    assert resumen(periodo="2026-11", seniority="Senior") == (2, 2, 2)
    assert resumen(periodo="2026-11", area="Operaciones / IT", seniority="Senior") == (1, 1, 1)
    assert resumen(periodo="2026-T4", area="Operaciones / IT", seniority="Senior") == (2, 2, 2)
    assert resumen(periodo="2026-11", area="Administracion", seniority="Junior") == (0, 0, 0)
    filtros = _metricas(db_session, empresa, admin, periodo="2026-11", area=" Administracion ").filtros
    assert filtros.area == "Administracion"


def test_el_filtro_de_seniority_junta_semi_sr_del_formulario_con_semi_senior_del_catalogo(db_session, empresa, admin, datos):
    # El formulario de búsquedas guarda «Semi Sr»; el catálogo (y la API) dicen «Semi Senior»: es el mismo nivel
    for seniority in ("Semi Sr", " semi senior ", "Semi Senior", "Senior"):
        busqueda = datos.busqueda(seniority=seniority, abierta=date(2026, 11, 2))
        datos.ingreso(busqueda, NOVIEMBRE + timedelta(days=3))

    def abiertas(seniority):
        return _metricas(db_session, empresa, admin, periodo="2026-11", seniority=seniority).cancelacion.busquedas_abiertas

    assert abiertas("Semi Senior") == 3
    assert abiertas("Senior") == 1
    assert abiertas(None) == 4


def test_las_opciones_salen_de_los_datos(db_session, empresa, admin, datos, data_factory, catalogo_seniority):
    datos.busqueda(area="Operaciones / IT", seniority="Senior")
    datos.busqueda(area="Operaciones / IT", seniority="Junior", abierta=date(2024, 5, 1))
    datos.busqueda(area="  Administracion ", seniority="")
    datos.busqueda(area=None, seniority=None)
    datos.busqueda(area="De otra empresa", empresa=data_factory.empresa())

    opciones = _metricas(db_session, empresa, admin, periodo="2026-11").opciones

    assert opciones.anios == [2024, 2025, 2026]


def test_las_seniorities_salen_del_catalogo_y_no_de_las_busquedas(
    db_session, empresa, admin, datos, catalogo_seniority
):
    """El combo lista el catálogo recruiting_niveles_seniority en su orden (id), aunque no haya búsquedas de ese nivel,
    y no lista valores sueltos de las búsquedas que no están en el catálogo."""
    datos.busqueda(seniority="Senior")
    datos.busqueda(seniority="Valor suelto")

    seniorities = _metricas(db_session, empresa, admin, periodo="2026-11").opciones.seniorities

    assert seniorities == catalogo_seniority
    assert "Valor suelto" not in seniorities


def test_el_filtro_de_seniority_usa_el_nombre_del_catalogo(db_session, empresa, admin, datos, catalogo_seniority):
    """La búsqueda guarda el nombre del nivel (sin clave foránea): se compara sin espacios ni mayúsculas, y aplica a
    todas las métricas."""
    for seniority in ("Semi Senior", " semi senior ", "Senior"):
        busqueda = datos.busqueda(seniority=seniority, estado="Ganada")
        datos.ingreso(busqueda, NOVIEMBRE + timedelta(days=3))
    datos.busqueda(seniority="Semi Senior", estado="Cancelada")

    m = _metricas(db_session, empresa, admin, periodo="2026-11", seniority="Semi Senior")

    assert m.tiempo_cierre.busquedas_cerradas == 2
    assert m.embudo.postulaciones == 2
    assert (m.cancelacion.busquedas_abiertas, m.cancelacion.canceladas) == (3, 1)
    vacio = _metricas(db_session, empresa, admin, periodo="2026-11", seniority="Trainee")
    assert vacio.tiempo_cierre.promedio_dias is None and vacio.cancelacion.tasa is None


# --- Todos los meses y todos los años ---------------------------------------------------------------------------------


def test_mes_y_anio_con_todos_se_combinan(db_session, empresa, admin, datos):
    """Noviembre + 2026, Todos los meses + 2026, Noviembre + Todos los años y todo el historial, en las tres
    métricas."""
    for abierta, cierre in (
        (date(2024, 11, 3), datetime(2024, 11, 20, 12)),
        (date(2025, 3, 3), datetime(2025, 3, 10, 12)),
        (date(2026, 2, 3), datetime(2026, 2, 13, 12)),
        (date(2026, 11, 2), datetime(2026, 11, 5, 12)),
    ):
        datos.ingreso(datos.busqueda(abierta=abierta, estado="Ganada"), cierre)

    def resumen(periodo):
        m = _metricas(db_session, empresa, admin, periodo=periodo)
        return m.tiempo_cierre.busquedas_cerradas, m.embudo.postulaciones, m.cancelacion.busquedas_abiertas

    assert resumen("2026-11") == (1, 1, 1)
    assert resumen("2026") == (2, 2, 2)
    assert resumen("todos-11") == (2, 2, 2)
    assert resumen("todos") == (4, 4, 4)
    assert resumen("todos-T1") == (2, 2, 2)
    # un mes sin datos se puede elegir y es «Sin datos», no cero inventado
    vacio = _metricas(db_session, empresa, admin, periodo="todos-07")
    assert vacio.tiempo_cierre.promedio_dias is None and vacio.cancelacion.tasa is None
    assert vacio.embudo.postulaciones == 0
    assert all(e.porcentaje_del_inicio is None for e in vacio.embudo.etapas)


@pytest.mark.parametrize("trimestre", [1, 2, 3, 4])
def test_cada_trimestre_filtra_todas_las_metricas(db_session, empresa, admin, datos, trimestre):
    """Una búsqueda cerrada por trimestre de 2026 y otra en el mismo trimestre de 2025: el trimestre de un año cuenta
    solo la suya, el de todos los años las dos; la evolución son sus meses (hasta hoy)."""
    for anio in (2025, 2026):
        for n in (1, 2, 3, 4):
            mes = (n - 1) * 3 + 2  # el mes del medio: feb, may, ago, nov
            busqueda = datos.busqueda(abierta=date(anio, mes, 2), estado="Ganada")
            datos.ingreso(busqueda, datetime(anio, mes, 7, 12))

    def resumen(periodo):
        m = _metricas(db_session, empresa, admin, periodo=periodo)
        return m.tiempo_cierre.busquedas_cerradas, m.embudo.postulaciones, m.cancelacion.busquedas_abiertas

    assert resumen(f"2026-T{trimestre}") == (1, 1, 1)
    assert resumen(f"todos-T{trimestre}") == (2, 2, 2)
    assert resumen(f"2025-T{trimestre}") == (1, 1, 1)

    m = _metricas(db_session, empresa, admin, periodo=f"2026-T{trimestre}")
    primer_mes = (trimestre - 1) * 3 + 1
    assert m.filtros.periodo.etiqueta == f"{trimestre}.º trimestre de 2026"
    assert (m.filtros.periodo.desde, m.tiempo_cierre.promedio_dias) == (date(2026, primer_mes, 1), 5.0)
    esperados = [f"2026-{mes:02d}" for mes in range(primer_mes, primer_mes + 3) if (2026, mes) <= (HOY.year, HOY.month)]
    assert [e.mes for e in m.tiempo_cierre.evolucion] == esperados
    assert [e.mes for e in m.embudo.evolucion] == esperados
    todos = _metricas(db_session, empresa, admin, periodo=f"todos-T{trimestre}")
    assert todos.filtros.periodo.etiqueta == f"{trimestre}.º trimestre de todos los años"
    assert {e.mes[5:] for e in todos.tiempo_cierre.evolucion} <= {f"{m:02d}" for m in range(primer_mes, primer_mes + 3)}


def test_la_evolucion_con_todos_los_anios_va_del_primer_dato_a_hoy(db_session, empresa, admin, datos):
    datos.ingreso(datos.busqueda(abierta=date(2024, 11, 3), estado="Ganada"), datetime(2024, 11, 13, 12))
    datos.ingreso(datos.busqueda(abierta=date(2026, 11, 2), estado="Ganada"), datetime(2026, 11, 5, 12))

    noviembres = _metricas(db_session, empresa, admin, periodo="todos-11")
    assert [m.mes for m in noviembres.tiempo_cierre.evolucion] == ["2024-11", "2025-11", "2026-11"]
    # el noviembre sin cierres es «Sin datos» (None), no cero
    assert [m.promedio_dias for m in noviembres.tiempo_cierre.evolucion] == [10.0, None, 3.0]
    assert noviembres.tiempo_cierre.promedio_dias == 6.5
    assert [m.postulados for m in noviembres.embudo.evolucion] == [1, 0, 1]

    historial = _metricas(db_session, empresa, admin, periodo="todos")
    meses = [m.mes for m in historial.tiempo_cierre.evolucion]
    assert (meses[0], meses[-1], len(meses)) == ("2024-11", "2026-11", 25)
    assert historial.opciones.anios == [2024, 2025, 2026]


def test_un_mes_futuro_del_anio_en_curso_se_puede_elegir(db_session, empresa, admin, datos):
    datos.ingreso(datos.busqueda(estado="Ganada"), NOVIEMBRE)
    m = _metricas(db_session, empresa, admin, periodo="2026-12")
    assert m.filtros.periodo.etiqueta == "Diciembre de 2026"
    assert m.tiempo_cierre.promedio_dias is None and m.tiempo_cierre.evolucion == []


# --- Áreas ------------------------------------------------------------------------------------------------------------


def test_las_areas_salen_de_los_departamentos_de_la_empresa(client, admin, empresa, datos, data_factory):
    """El combo lista nomina_departamentos de la empresa activa (sin borrados ni repetidos) y, además, las áreas de las
    búsquedas que no tienen departamento equivalente, para que ninguna búsqueda quede fuera del filtro."""
    for nombre in ("Soporte IT", "Administración", " Comercial ", "Comercial"):
        datos.departamento(nombre)
    datos.departamento("Dado de baja", borrado=True)
    datos.departamento("De otra empresa", empresa=data_factory.empresa())
    datos.busqueda(area="Solo en una busqueda")

    respuesta = client.get(URL, params={"periodo": "2026-11"}, headers=auth_headers(admin, empresa))

    assert respuesta.status_code == 200
    assert respuesta.json()["opciones"]["areas"] == ["Administración", "Comercial", "Solo en una busqueda", "Soporte IT"]


def test_las_areas_no_dependen_del_periodo_ni_de_los_filtros(db_session, empresa, admin, datos):
    for nombre in ("Operaciones", "Calidad"):
        datos.departamento(nombre)

    opciones = {
        periodo: _metricas(db_session, empresa, admin, periodo=periodo).opciones.areas
        for periodo in ("2026-11", "2020-01", "todos-07", "todos", "2026-T4")
    }

    assert all(areas == ["Calidad", "Operaciones"] for areas in opciones.values())
    filtrada = _metricas(db_session, empresa, admin, periodo="2026-11", area="Calidad", seniority="Junior")
    assert filtrada.opciones.areas == ["Calidad", "Operaciones"]


def test_el_filtro_de_area_aplica_a_todas_las_metricas(db_session, empresa, admin, datos):
    """Tiempo de cierre, postulaciones, embudo y cancelación; el área elegida coincide con sus variantes de
    escritura."""

    def busqueda_con_ingreso(area, estado="Ganada"):
        busqueda = datos.busqueda(area=area, estado=estado)
        datos.ingreso(busqueda, NOVIEMBRE + timedelta(days=3))
        return busqueda

    busqueda_con_ingreso("Administración")
    busqueda_con_ingreso(" administracion ")
    datos.postulacion(datos.busqueda(area="Administracion", estado="Cancelada"))
    busqueda_con_ingreso("Operaciones / IT")
    datos.busqueda(area="Operaciones / IT", estado="Suspendida")

    m = _metricas(db_session, empresa, admin, periodo="2026-11", area="Administracion")

    assert m.filtros.area == "Administracion"
    assert (m.tiempo_cierre.busquedas_cerradas, m.tiempo_cierre.promedio_dias) == (2, 6.0)
    assert m.embudo.postulaciones == 3
    assert {e.clave: e.cantidad for e in m.embudo.etapas}["ingresos"] == 2
    assert (m.cancelacion.busquedas_abiertas, m.cancelacion.canceladas, m.cancelacion.suspendidas) == (3, 1, 0)

    otra = _metricas(db_session, empresa, admin, periodo="2026-11", area="OPERACIONES / IT")
    assert (otra.tiempo_cierre.busquedas_cerradas, otra.embudo.postulaciones) == (1, 1)
    assert (otra.cancelacion.busquedas_abiertas, otra.cancelacion.suspendidas) == (2, 1)

    sin_busquedas = _metricas(db_session, empresa, admin, periodo="2026-11", area="Area inexistente")
    assert sin_busquedas.tiempo_cierre.promedio_dias is None and sin_busquedas.cancelacion.tasa is None
    assert sin_busquedas.embudo.postulaciones == 0


def test_las_areas_son_las_de_la_empresa_activa(client, admin, empresa, datos, data_factory):
    otra = data_factory.empresa()
    data_factory.asignar_empresa(admin, otra)
    datos.departamento("Marketing")
    datos.departamento("Solo de la otra empresa", empresa=otra)

    def areas(en_empresa):
        respuesta = client.get(URL, params={"periodo": "todos"}, headers=auth_headers(admin, en_empresa))
        assert respuesta.status_code == 200
        return respuesta.json()["opciones"]["areas"]

    assert areas(empresa) == ["Marketing"]
    assert areas(otra) == ["Solo de la otra empresa"]


# --- Multitenancy -----------------------------------------------------------------------------------------------------


def test_cada_empresa_ve_solo_sus_datos(client, admin, empresa, datos, data_factory):
    """Con la empresa activa del token, la cuenta del dashboard ve solo los datos de esa empresa."""
    otra = data_factory.empresa()
    data_factory.asignar_empresa(admin, otra)
    for e in (empresa, otra):
        busqueda = datos.busqueda(empresa=e, estado="Cancelada")
        datos.postulacion(busqueda)
    datos.busqueda(empresa=otra, estado="Suspendida")

    propias = client.get(URL, params={"periodo": "2026-11"}, headers=auth_headers(admin, empresa)).json()
    ajenas = client.get(URL, params={"periodo": "2026-11"}, headers=auth_headers(admin, otra)).json()

    assert (propias["cancelacion"]["busquedas_abiertas"], propias["embudo"]["postulaciones"]) == (1, 1)
    assert (ajenas["cancelacion"]["busquedas_abiertas"], ajenas["cancelacion"]["suspendidas"]) == (2, 1)


def test_el_externo_ve_solo_las_metricas_de_sus_busquedas(db_session, empresa, datos, usuario_con_grupo):
    externo = usuario_con_grupo("EXTERNOS")
    asignada = datos.busqueda(externo=externo, area="Operaciones / IT")
    datos.postulacion(asignada)
    datos.busqueda(estado="Cancelada", area="Administracion")
    datos.postulacion(datos.busqueda())
    datos.postulacion(datos.busqueda(), creada=datetime(2023, 5, 1))  # ajena y vieja: tampoco suma años

    metricas = _metricas(db_session, empresa, externo, periodo="2026-11")

    assert metricas.cancelacion.busquedas_abiertas == 1 and metricas.cancelacion.canceladas == 0
    assert metricas.embudo.postulaciones == 1
    assert metricas.opciones.anios == [2026]
    assert "tenés asignadas" in metricas.notas[0]


# --- Sección gerencial ------------------------------------------------------------------------------------------------


def test_volumen_de_busquedas_por_mes(db_session, empresa, admin, datos):
    """Abiertas y canceladas por mes de apertura; cerradas por mes del primer pase a Ingreso."""
    datos.busqueda(abierta=date(2026, 9, 3))
    datos.busqueda(abierta=date(2026, 9, 10), estado="Cancelada")
    datos.busqueda(abierta=date(2026, 10, 1), estado="Suspendida")
    ganada = datos.busqueda(abierta=date(2026, 9, 20), estado="Ganada")
    datos.ingreso(ganada, datetime(2026, 11, 4, 12))  # abierta en septiembre, cerrada en noviembre

    volumen = {v.mes: (v.abiertas, v.cerradas, v.canceladas) for v in _metricas(
        db_session, empresa, admin, periodo="2026-T4"
    ).gerencial.volumen}
    assert volumen == {"2026-10": (1, 0, 0), "2026-11": (0, 1, 0)}

    anual = {v.mes: (v.abiertas, v.cerradas, v.canceladas) for v in _metricas(
        db_session, empresa, admin, periodo="2026"
    ).gerencial.volumen}
    assert anual["2026-09"] == (3, 0, 1)
    assert anual["2026-11"] == (0, 1, 0)
    assert len(anual) == 11  # de enero al mes actual


def test_ingresos_por_mes_cuentan_personas_una_vez_y_respetan_los_filtros(db_session, empresa, admin, datos):
    a = datos.busqueda(abierta=date(2026, 10, 1), estado="Ganada", area="Calidad", seniority="Senior")
    datos.ingreso(a, datetime(2026, 10, 20, 12))
    b = datos.busqueda(abierta=date(2026, 10, 2), estado="Ganada", area="Marketing", seniority="Junior")
    datos.ingreso(b, datetime(2026, 11, 3, 12))
    datos.ingreso(b, datetime(2026, 11, 5, 12))  # otra persona en la misma búsqueda: suma

    def ingresos(**filtros):
        m = _metricas(db_session, empresa, admin, periodo="2026-T4", **filtros)
        return {i.mes: i.ingresos for i in m.gerencial.ingresos}

    assert ingresos() == {"2026-10": 1, "2026-11": 2}
    assert ingresos(area="Calidad") == {"2026-10": 1, "2026-11": 0}
    assert ingresos(seniority="Junior") == {"2026-10": 0, "2026-11": 2}
    sin_datos = _metricas(db_session, empresa, admin, periodo="2025-T1").gerencial
    assert all(i.ingresos == 0 for i in sin_datos.ingresos) and all(v.abiertas == 0 for v in sin_datos.volumen)


# --- Eficiencia -------------------------------------------------------------------------------------------------------


def _consultas(funcion) -> int:
    sentencias = []

    def contar(conn, cursor, statement, *args):
        sentencias.append(statement)

    event.listen(engine, "before_cursor_execute", contar)
    try:
        funcion()
    finally:
        event.remove(engine, "before_cursor_execute", contar)
    return len(sentencias)


def test_la_cantidad_de_consultas_no_crece_con_los_datos(db_session, empresa, admin, datos):
    def cargar():
        busqueda = datos.busqueda(estado="Ganada")
        datos.movimientos(datos.postulacion(busqueda, etapa="Oferta"), *FLUJO[1:7])
        datos.ingreso(busqueda, NOVIEMBRE + timedelta(days=9))

    cargar()
    pocas = _consultas(lambda: _metricas(db_session, empresa, admin, periodo="2026-T4"))
    for _ in range(10):
        cargar()
    muchas = _consultas(lambda: _metricas(db_session, empresa, admin, periodo="2026-T4"))

    assert pocas == muchas
    assert muchas <= 13


# --- Tasa de aceptación de ofertas -----------------------------------------------------------------------------------------


def _aceptacion(db_session, empresa, admin, **filtros):
    return _metricas(db_session, empresa, admin, **filtros).aceptacion_ofertas


def test_la_aceptacion_es_aceptadas_sobre_todas_las_ofertas_enviadas(db_session, empresa, admin, datos):
    busqueda = datos.busqueda()
    for estado in ("Aceptada", "Aceptada", "Pendiente", "Rechazada"):
        datos.oferta(datos.postulacion(busqueda), estado=estado, envio=date(2026, 11, 10))

    ofertas = _aceptacion(db_session, empresa, admin, periodo="2026-11")

    assert ofertas.disponible
    assert (ofertas.ofertas_realizadas, ofertas.ofertas_aceptadas) == (4, 2)
    assert (ofertas.ofertas_pendientes, ofertas.ofertas_rechazadas) == (1, 1)
    assert ofertas.tasa == 50.0  # las pendientes cuentan en el total, no como aceptadas


def test_una_postulacion_con_varias_ofertas_cuenta_cada_oferta(db_session, empresa, admin, datos):
    postulacion = datos.postulacion(datos.busqueda())
    datos.oferta(postulacion, estado="Rechazada", envio=date(2026, 11, 3))
    datos.oferta(postulacion, estado="Aceptada", envio=date(2026, 11, 12))

    ofertas = _aceptacion(db_session, empresa, admin, periodo="2026-11")

    assert (ofertas.ofertas_realizadas, ofertas.ofertas_aceptadas, ofertas.ofertas_rechazadas) == (2, 1, 1)
    assert ofertas.tasa == 50.0


def test_las_ofertas_dadas_de_baja_no_cuentan(db_session, empresa, admin, datos):
    postulacion = datos.postulacion(datos.busqueda())
    datos.oferta(postulacion, estado="Aceptada", envio=date(2026, 11, 10))
    datos.oferta(postulacion, estado="Aceptada", envio=date(2026, 11, 11), borrada=True)

    assert _aceptacion(db_session, empresa, admin, periodo="2026-11").ofertas_realizadas == 1


def test_sin_ofertas_es_sin_datos_y_no_un_cero_enganoso(db_session, empresa, admin, datos):
    datos.postulacion(datos.busqueda())

    ofertas = _aceptacion(db_session, empresa, admin, periodo="2026-11")

    assert ofertas.disponible is False and ofertas.tasa is None and ofertas.ofertas_realizadas == 0
    assert "No hay ofertas enviadas" in ofertas.motivo_no_disponible
    # sin ninguna postulación tampoco falla
    assert _aceptacion(db_session, empresa, admin, periodo="2020-01").tasa is None


def test_el_periodo_de_una_oferta_es_su_fecha_de_envio_con_el_estado_de_hoy(db_session, empresa, admin, datos):
    """Enviada en noviembre y aceptada en diciembre: es de noviembre, ya Aceptada."""
    datos.oferta(datos.postulacion(datos.busqueda()), estado="Aceptada", envio=date(2026, 11, 20), respuesta=date(2026, 12, 4))

    noviembre = _aceptacion(db_session, empresa, admin, periodo="2026-11")
    diciembre = _aceptacion(db_session, empresa, admin, periodo="2026-12")

    assert (noviembre.ofertas_realizadas, noviembre.ofertas_aceptadas, noviembre.tasa) == (1, 1, 100.0)
    assert diciembre.ofertas_realizadas == 0
    assert _aceptacion(db_session, empresa, admin, periodo="2026-T4").ofertas_realizadas == 1
    assert _aceptacion(db_session, empresa, admin, periodo="2026").ofertas_realizadas == 1
    assert _aceptacion(db_session, empresa, admin, periodo="todos-11").ofertas_realizadas == 1
    assert _aceptacion(db_session, empresa, admin, periodo="todos-12").ofertas_realizadas == 0


def test_la_aceptacion_respeta_area_seniority_y_empresa(db_session, empresa, admin, datos, data_factory):
    tecnologia = datos.busqueda(area="Tecnologia", seniority="Senior")
    calidad = datos.busqueda(area="Calidad", seniority="Junior")
    datos.oferta(datos.postulacion(tecnologia), estado="Aceptada", envio=date(2026, 11, 10))
    datos.oferta(datos.postulacion(calidad), estado="Rechazada", envio=date(2026, 11, 10))
    otra = Datos(db_session, data_factory.empresa())
    p_ajena = otra.postulacion(otra.busqueda(area="Tecnologia", seniority="Senior"))
    otra.oferta(p_ajena, estado="Rechazada", envio=date(2026, 11, 10))

    todas = _aceptacion(db_session, empresa, admin, periodo="2026-11")
    de_tecnologia = _aceptacion(db_session, empresa, admin, periodo="2026-11", area="tecnologia")
    junior = _aceptacion(db_session, empresa, admin, periodo="2026-11", seniority="Junior")
    combinado = _aceptacion(db_session, empresa, admin, periodo="2026-11", area="Calidad", seniority="Senior")

    assert (todas.ofertas_realizadas, todas.tasa) == (2, 50.0)  # la oferta de la otra empresa no entra
    assert (de_tecnologia.ofertas_realizadas, de_tecnologia.tasa) == (1, 100.0)
    assert (junior.ofertas_realizadas, junior.tasa) == (1, 0.0)  # 0 % real: hay ofertas y ninguna se aceptó
    assert combinado.ofertas_realizadas == 0 and combinado.tasa is None


# --- Áreas: todas las búsquedas se pueden filtrar -------------------------------------------------------------------------


def test_las_areas_incluyen_las_de_las_busquedas_sin_departamento_y_unen_solo_variantes_de_escritura(
    db_session, empresa, admin, datos, data_factory
):
    datos.departamento("Administración")
    datos.departamento("Operaciones")
    for area in ("Operaciones / IT", "ADMINISTRACION", " administración ", "Operaciones", "Soporte  IT", "soporte it"):
        datos.postulacion(datos.busqueda(area=area))
    otra = Datos(db_session, data_factory.empresa())
    otra.busqueda(area="Solo de la otra empresa")

    areas = _metricas(db_session, empresa, admin, periodo="2026-11").opciones.areas

    # «Operaciones» y «Operaciones / IT» son áreas distintas (no se unen por parecidos); las variantes de escritura, una
    assert areas == ["Administración", "Operaciones", "Operaciones / IT", "Soporte IT"]


def test_cada_busqueda_cae_en_exactamente_una_opcion_de_area(db_session, empresa, admin, datos):
    datos.departamento("Administración")
    for area in ("Operaciones / IT", "ADMINISTRACION", "administración ", "Operaciones", "Calidad", "Calidad "):
        datos.busqueda(area=area)
    todas = _metricas(db_session, empresa, admin, periodo="2026-11")

    por_area = {
        area: _metricas(db_session, empresa, admin, periodo="2026-11", area=area).cancelacion.busquedas_abiertas
        for area in todas.opciones.areas
    }

    assert sum(por_area.values()) == todas.cancelacion.busquedas_abiertas == 6  # ninguna se pierde ni se repite
    assert por_area == {"Administración": 2, "Calidad": 2, "Operaciones": 1, "Operaciones / IT": 1}


# --- Volumen: suspendidas ---------------------------------------------------------------------------------------------------


def test_el_volumen_separa_canceladas_de_suspendidas(db_session, empresa, admin, datos):
    for estado in ("Abierta", "Abierta", "Cancelada", "Suspendida", "Suspendida", "Suspendida"):
        datos.busqueda(estado=estado)
    datos.busqueda(estado="Suspendida", abierta=date(2026, 10, 7))

    gerencial = _metricas(db_session, empresa, admin, periodo="2026-T4").gerencial
    por_mes = {v.mes: v for v in gerencial.volumen}

    nov = por_mes["2026-11"]
    assert (nov.abiertas, nov.canceladas, nov.suspendidas) == (6, 1, 3)
    assert por_mes["2026-10"].suspendidas == 1 and por_mes["2026-10"].canceladas == 0
    assert nov.canceladas + nov.suspendidas <= nov.abiertas  # un estado por búsqueda: nunca en las dos categorías


def test_el_volumen_de_suspendidas_respeta_filtros_y_la_tasa_de_cancelacion_no_cambia(db_session, empresa, admin, datos):
    datos.busqueda(estado="Suspendida", area="Tecnologia", seniority="Senior")
    datos.busqueda(estado="Suspendida", area="Calidad", seniority="Junior")
    datos.busqueda(estado="Cancelada", area="Tecnologia", seniority="Senior")
    datos.busqueda(estado="Abierta", area="Tecnologia", seniority="Senior")

    todas = _metricas(db_session, empresa, admin, periodo="2026-11")
    filtradas = _metricas(db_session, empresa, admin, periodo="2026-11", area="Tecnologia", seniority="Senior")

    assert [v.suspendidas for v in todas.gerencial.volumen] == [2]
    assert [v.suspendidas for v in filtradas.gerencial.volumen] == [1]
    # la tasa sigue siendo (canceladas + suspendidas) / búsquedas del período
    assert (todas.cancelacion.canceladas, todas.cancelacion.suspendidas, todas.cancelacion.tasa) == (1, 2, 75.0)
    assert filtradas.cancelacion.tasa == 66.7


# --- Evolución agrupada por mes, trimestre o año ----------------------------------------------------------------------------


def _cierres_de_octubre_y_noviembre(datos):
    """Una búsqueda abierta el 1/10 y cerrada el 11/10 (10 días) y otra abierta el 2/11 y cerrada el 22/11 (20 días)."""
    octubre = datos.busqueda(abierta=date(2026, 10, 1), estado="Ganada")
    datos.ingreso(octubre, datetime(2026, 10, 11, 12))
    noviembre = datos.busqueda(abierta=date(2026, 11, 2), estado="Ganada")
    datos.ingreso(noviembre, datetime(2026, 11, 22, 12))


def test_el_tiempo_de_cierre_se_agrupa_por_la_fecha_del_cierre(db_session, empresa, admin, datos):
    _cierres_de_octubre_y_noviembre(datos)

    def evolucion(agrupacion):
        cierre = _metricas(db_session, empresa, admin, periodo="2026", agrupacion=agrupacion).tiempo_cierre
        return {m.mes: (m.busquedas_cerradas, m.promedio_dias) for m in cierre.evolucion}

    mensual = evolucion("mes")
    assert len(mensual) == 11 and mensual["2026-10"] == (1, 10.0) and mensual["2026-11"] == (1, 20.0)
    assert mensual["2026-03"] == (0, None)  # un período sin datos queda vacío, no se inventa un valor

    trimestral = evolucion("trimestre")
    assert list(trimestral) == ["2026-T1", "2026-T2", "2026-T3", "2026-T4"]
    assert trimestral["2026-T4"] == (2, 15.0) and trimestral["2026-T1"] == (0, None)

    assert evolucion("anio") == {"2026": (2, 15.0)}  # el promedio ponderado de los dos cierres


def test_el_promedio_del_periodo_no_depende_de_la_agrupacion(db_session, empresa, admin, datos):
    _cierres_de_octubre_y_noviembre(datos)

    promedios = {
        a: _metricas(db_session, empresa, admin, periodo="2026", agrupacion=a).tiempo_cierre.promedio_dias
        for a in ("mes", "trimestre", "anio")
    }

    assert set(promedios.values()) == {15.0}


def test_el_volumen_gerencial_sigue_siendo_mensual_con_cualquier_agrupacion(db_session, empresa, admin, datos):
    _cierres_de_octubre_y_noviembre(datos)

    for agrupacion in ("mes", "trimestre", "anio"):
        gerencial = _metricas(db_session, empresa, admin, periodo="2026", agrupacion=agrupacion).gerencial
        cerradas = {v.mes: v.cerradas for v in gerencial.volumen}
        assert cerradas["2026-10"] == 1 and cerradas["2026-11"] == 1 and len(cerradas) == 11


def test_el_embudo_agrupa_por_la_cohorte_de_ingreso_al_proceso(db_session, empresa, admin, datos):
    busqueda = datos.busqueda(abierta=date(2026, 10, 1))
    # entró en octubre y llegó a entrevistas en noviembre: sigue en la cohorte de octubre
    avanzo = datos.postulacion(busqueda, creada=OCTUBRE)
    datos.movimientos(avanzo, *FLUJO[1:3], desde=NOVIEMBRE)
    datos.postulacion(busqueda, creada=NOVIEMBRE)

    def evolucion(agrupacion):
        embudo = _metricas(db_session, empresa, admin, periodo="2026", agrupacion=agrupacion).embudo
        return {m.mes: (m.postulados, m.entrevistas) for m in embudo.evolucion}

    mensual = evolucion("mes")
    assert mensual["2026-10"] == (1, 1) and mensual["2026-11"] == (1, 0) and mensual["2026-05"] == (0, 0)
    trimestral = evolucion("trimestre")
    assert trimestral["2026-T4"] == (2, 1) and trimestral["2026-T2"] == (0, 0)
    assert evolucion("anio") == {"2026": (2, 1)}


def test_la_agrupacion_trimestral_y_anual_con_todos_los_anios(db_session, empresa, admin, datos):
    busqueda = datos.busqueda(abierta=date(2025, 2, 1))
    datos.postulacion(busqueda, creada=datetime(2025, 2, 10, 12))
    datos.postulacion(busqueda, creada=NOVIEMBRE)

    def claves(agrupacion):
        embudo = _metricas(db_session, empresa, admin, periodo="todos", agrupacion=agrupacion).embudo
        return [m.mes for m in embudo.evolucion]

    assert claves("anio") == ["2025", "2026"]
    assert claves("trimestre")[0] == "2025-T1" and claves("trimestre")[-1] == "2026-T4"
    assert len(claves("trimestre")) == 8


def test_la_agrupacion_llega_por_la_api_y_se_valida(client, admin, empresa):
    cabeceras = auth_headers(admin, empresa)
    cuerpo = client.get(URL, params={"periodo": "2026", "agrupacion": "trimestre"}, headers=cabeceras).json()
    assert cuerpo["filtros"]["agrupacion"] == "trimestre"
    assert client.get(URL, params={"agrupacion": "semana"}, headers=cabeceras).status_code == 422
    assert client.get(URL, headers=cabeceras).json()["filtros"]["agrupacion"] == "mes"
