"""Métricas del Dashboard de Recruiting (GET /api/v1/recruiting/dashboard/metricas): acceso por perfil y la excepción
de admin@admin.com, multitenancy y alcance, y los cálculos de tiempo de cierre, embudo, aceptación de ofertas y
cancelación con sus filtros de período, área y seniority."""

import uuid
from datetime import date, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import event

from backend.database import engine
from backend.modules.recruiting import metricas_dashboard
from backend.modules.recruiting.metricas_dashboard import MetricasDashboardService
from backend.modules.recruiting.models import Candidato, GestionBusqueda, HistorialPipeline, Solicitud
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
    usuario = data_factory.usuario(rol="admin")
    data_factory.asignar_empresa(usuario, empresa)
    return usuario


@pytest.fixture
def cuenta_manager(data_factory, empresa):
    usuario = data_factory.usuario(rol="admin", email="admin@admin.com")
    data_factory.asignar_empresa(usuario, empresa)
    return usuario


def _metricas(db_session, empresa, usuario, hoy=HOY, **filtros):
    return MetricasDashboardService.obtener(
        db_session, empresa.id, usuario, RecruitingMetricasFiltros(**filtros), hoy=hoy
    )


def _etapas(embudo):
    return {e.clave: e for e in embudo.etapas}


# --- Acceso: todos los perfiles con el ítem, salvo admin@admin.com ---------------------------------------------------


def test_sin_token_responde_401(client):
    assert client.get(URL).status_code == 401


def test_sin_el_item_dashboard_responde_403(client, usuario_con_grupo, empresa):
    usuario = usuario_con_grupo(permisos=["recruiting", "recruiting.candidatos"])
    respuesta = client.get(URL, headers=auth_headers(usuario, empresa))
    assert respuesta.status_code == 403
    assert respuesta.json()["detail"] == "No tenés acceso a 'dashboard'"


@pytest.mark.parametrize("grupo", ["Reclutadores", "Lideres Tecnicos", "Comercial", "EXTERNOS"])
def test_todos_los_perfiles_con_el_item_acceden(client, usuario_con_grupo, empresa, grupo):
    usuario = usuario_con_grupo(grupo)
    respuesta = client.get(URL, params={"periodo": "2026-11"}, headers=auth_headers(usuario, empresa))
    assert respuesta.status_code == 200
    assert respuesta.json()["filtros"]["periodo"]["clave"] == "2026-11"


def test_un_administrador_que_no_es_admin_admin_com_accede(client, admin, empresa):
    assert client.get(URL, headers=auth_headers(admin, empresa)).status_code == 200


def test_admin_admin_com_usa_solo_el_manager_dashboard(client, cuenta_manager, empresa):
    respuesta = client.get(URL, headers=auth_headers(cuenta_manager, empresa))
    assert respuesta.status_code == 403
    assert respuesta.json() == {"detail": "Esta cuenta usa el Manager Dashboard de Recruiting."}
    # su dashboard sigue igual: el Manager Dashboard le responde
    assert (
        client.get("/api/v1/recruiting/manager-dashboard", headers=auth_headers(cuenta_manager, empresa)).status_code
        == 200
    )


def test_la_excepcion_no_distingue_mayusculas(db_session, empresa, data_factory):
    usuario = data_factory.usuario(rol="admin", email="Admin@Admin.com")
    with pytest.raises(HTTPException) as error:
        _metricas(db_session, empresa, usuario)
    assert error.value.status_code == 403


def test_el_contrato_declara_el_operation_id_y_la_respuesta_tipada(client):
    operacion = client.get("/openapi.json").json()["paths"][URL]["get"]
    assert operacion["operationId"] == "recruiting_dashboard_metricas"
    esquema = operacion["responses"]["200"]["content"]["application/json"]["schema"]
    assert esquema == {"$ref": "#/components/schemas/RecruitingMetricas"}
    assert {p["name"] for p in operacion["parameters"]} == {"periodo", "area", "seniority"}


@pytest.mark.parametrize("periodo", ["2026-13", "2026-00", "2026-T5", "26-11", "nov-26", "1999"])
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
    datos.movimientos(datos.postulacion(busqueda, etapa="Ingreso"), *FLUJO[1:])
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
        "desde": "Entrevistas",
        "hasta": "Ofertas",
        "perdida_porcentaje": 66.7,
        "perdidas": 2,
    }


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

    assert ofertas.disponible is False
    assert ofertas.tasa is None and ofertas.ofertas_realizadas is None and ofertas.ofertas_aceptadas is None
    assert "no registra ofertas" in ofertas.motivo_no_disponible and ofertas.dato_necesario


# --- 4.4 Cancelación ----------------------------------------------------------------------------------------------------


def test_tasa_de_cancelacion_con_canceladas_y_suspendidas(db_session, empresa, admin, datos):
    for estado in ("Abierta", "Cancelada", "Suspendida", "Ganada", " cancelada "):
        datos.busqueda(estado=estado)
    datos.busqueda(estado="Cancelada", abierta=date(2026, 10, 31))  # se abrió en otro período

    cancelacion = _metricas(db_session, empresa, admin, periodo="2026-11").cancelacion

    assert (cancelacion.busquedas_abiertas, cancelacion.canceladas, cancelacion.suspendidas) == (5, 2, 1)
    assert cancelacion.tasa == 60.0
    assert cancelacion.historica_disponible is False and "no guarda" in cancelacion.limitacion


def test_cancelacion_cuenta_cada_busqueda_una_vez(db_session, empresa, admin, datos):
    cancelada = datos.busqueda(estado="Cancelada")
    for _ in range(3):
        datos.postulacion(cancelada)

    cancelacion = _metricas(db_session, empresa, admin, periodo="2026-11").cancelacion

    assert (cancelacion.busquedas_abiertas, cancelacion.canceladas, cancelacion.tasa) == (1, 1, 100.0)


def test_cancelacion_sin_busquedas_es_sin_datos(db_session, empresa, admin):
    cancelacion = _metricas(db_session, empresa, admin, periodo="2026-11").cancelacion
    assert cancelacion.busquedas_abiertas == 0 and cancelacion.tasa is None


# --- Filtros combinados -------------------------------------------------------------------------------------------------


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


def test_las_opciones_salen_de_los_datos(db_session, empresa, admin, datos, data_factory):
    datos.busqueda(area="Operaciones / IT", seniority="Senior")
    datos.busqueda(area="Operaciones / IT", seniority="Junior", abierta=date(2024, 5, 1))
    datos.busqueda(area="  Administracion ", seniority="")
    datos.busqueda(area=None, seniority=None)
    datos.busqueda(area="De otra empresa", empresa=data_factory.empresa())

    opciones = _metricas(db_session, empresa, admin, periodo="2026-11").opciones

    assert opciones.areas == ["Administracion", "Operaciones / IT"]
    assert set(opciones.seniorities) == {"Junior", "Senior"}
    assert opciones.anios == [2024, 2025, 2026]


# --- Multitenancy y alcance ---------------------------------------------------------------------------------------------


def test_cada_empresa_ve_solo_sus_datos(client, empresa, datos, data_factory, usuario_con_grupo):
    otra = data_factory.empresa()
    for e in (empresa, otra):
        busqueda = datos.busqueda(empresa=e, estado="Cancelada")
        datos.postulacion(busqueda)
    datos.busqueda(empresa=otra, estado="Suspendida")
    usuario_otra = usuario_con_grupo(en_empresa=otra)

    propias = client.get(URL, params={"periodo": "2026-11"}, headers=auth_headers(usuario_con_grupo(), empresa)).json()
    ajenas = client.get(URL, params={"periodo": "2026-11"}, headers=auth_headers(usuario_otra, otra)).json()

    assert (propias["cancelacion"]["busquedas_abiertas"], propias["embudo"]["postulaciones"]) == (1, 1)
    assert (ajenas["cancelacion"]["busquedas_abiertas"], ajenas["cancelacion"]["suspendidas"]) == (2, 1)
    # con un token de su empresa, un usuario no llega a los datos de otra
    assert client.get(URL, headers=auth_headers(usuario_otra, empresa)).status_code == 403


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
    assert metricas.opciones.areas == ["Operaciones / IT"]
    assert metricas.opciones.anios == [2026]
    assert "tenés asignadas" in metricas.notas[0]


# --- Eficiencia ---------------------------------------------------------------------------------------------------------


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
    assert muchas <= 12
