"""Manager Dashboard de Recruiting (GET /api/v1/recruiting/manager-dashboard): acceso exclusivo de administradores y
cálculos. Las reglas son las de ManagerDashboardService del módulo original (modulo-recluiter)."""

import uuid
from datetime import datetime, timedelta

import pytest

from backend.core.utils import utc_now
from backend.modules.recruiting.models import Candidato, GestionBusqueda, HistorialPipeline, Solicitud
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

URL = "/api/v1/recruiting/manager-dashboard"
PERMISOS_DASHBOARD = ["recruiting", "recruiting.dashboard"]
PRESENTADO = datetime(2025, 1, 6, 12, 0, 0)  # bien en el pasado: los días sin movimiento no dependen de la fecha de hoy


def _dias(n):
    return PRESENTADO + timedelta(days=n)


@pytest.fixture
def empresa(data_factory):
    return data_factory.empresa()


@pytest.fixture
def admin(data_factory, empresa):
    usuario = data_factory.usuario(rol="admin")
    data_factory.asignar_empresa(usuario, empresa)
    return usuario


@pytest.fixture
def usuario_con_grupo(data_factory, empresa):
    def crear(nombre_grupo="Reclutadores Test", permisos=PERMISOS_DASHBOARD):
        usuario = data_factory.usuario()
        grupo = data_factory.grupo(
            nombre=f"{nombre_grupo} {uuid.uuid4().hex[:6]}" if nombre_grupo != "EXTERNOS" else nombre_grupo
        )
        data_factory.asignar_empresa(usuario, empresa)
        data_factory.asignar_grupo(usuario, grupo, empresa)
        data_factory.permisos(grupo, permisos)
        return usuario

    return crear


class Datos:
    """Postulaciones mínimas para los tests."""

    def __init__(self, session, empresa):
        self.session = session
        self.empresa = empresa

    def _guardar(self, objeto):
        self.session.add(objeto)
        self.session.flush()
        return objeto

    def busqueda(self, externo, titulo="Backend Python", empresa=None, **atributos):
        """`atributos` pisa los de la búsqueda (area, seniority...); sin ellos quedan los de siempre del modelo."""
        return self._guardar(
            Solicitud(
                empresa_id=(empresa or self.empresa).id,
                cliente="ACME",
                titulo=titulo,
                estado="Abierta",
                activo=True,
                externo_id=externo.id,
                **atributos,
            )
        )

    def postulacion(
        self, busqueda, creador, *, etapa, estado="En proceso", motivo=None, movimientos=(), cambio=None, presentado=None
    ):
        """Candidato creado por `creador`, presentado en PRESENTADO, con su recorrido [(anterior, nueva, día)]."""
        candidato = self._guardar(
            Candidato(
                empresa_id=busqueda.empresa_id,
                nombre="Cand",
                apellido=uuid.uuid4().hex[:6],
                email=f"{uuid.uuid4().hex}@example.com",
                headline="Dev",
                seniority="Senior",
                activo=True,
                creador_id=creador.id,
            )
        )
        self._guardar(
            GestionBusqueda(
                empresa_id=busqueda.empresa_id,
                oportunidad_id=busqueda.id,
                candidato_id=candidato.id,
                etapa_actual=etapa,
                estado=estado,
                motivo_descarte=motivo,
                fecha_cambio_etapa=cambio or (_dias(movimientos[-1][2]) if movimientos else PRESENTADO),
                created_at=presentado or PRESENTADO,
            )
        )
        for anterior, nueva, dia in movimientos:
            self._guardar(
                HistorialPipeline(
                    empresa_id=busqueda.empresa_id,
                    oportunidad_id=busqueda.id,
                    candidato_id=candidato.id,
                    etapa_anterior=anterior,
                    etapa_nueva=nueva,
                    created_at=_dias(dia),
                )
            )
        return candidato


@pytest.fixture
def datos(db_session, empresa):
    return Datos(db_session, empresa)


@pytest.fixture
def externo(usuario_con_grupo):
    return usuario_con_grupo("EXTERNOS", permisos=PERMISOS_DASHBOARD)


# --- Acceso ---------------------------------------------------------------------------------------------------------


def test_sin_token_responde_401(client):
    assert client.get(URL).status_code == 401


def test_el_admin_accede(client, admin, empresa):
    respuesta = client.get(URL, headers=auth_headers(admin, empresa))
    assert respuesta.status_code == 200
    assert set(respuesta.json()) == {
        "filtros",
        "umbrales",
        "granularidad_evolucion",
        "criterios",
        "resumen",
        "externos",
        "tiempos",
        "alertas",
        "opciones_usuarios",
        "opciones_busquedas",
        "no_disponible",
    }


def test_un_recruiter_con_permiso_de_dashboard_no_accede(client, usuario_con_grupo, empresa):
    reclutador = usuario_con_grupo("Recruiting")
    respuesta = client.get(URL, headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 403
    assert "resumen" not in respuesta.json()


def test_un_externo_no_accede(client, externo, empresa):
    assert client.get(URL, headers=auth_headers(externo, empresa)).status_code == 403


def test_un_usuario_sin_permisos_no_accede(client, usuario_con_grupo, empresa):
    sin_permisos = usuario_con_grupo(permisos=["configuracion"])
    assert client.get(URL, headers=auth_headers(sin_permisos, empresa)).status_code == 403


def test_el_email_admin_no_alcanza_si_el_rol_no_es_admin(client, data_factory, empresa):
    # La identificación es por rol (require_admin), no por email como en el módulo original
    impostor = data_factory.usuario(rol="usuario", email="admin@admin.com")
    data_factory.asignar_empresa(impostor, empresa)
    assert client.get(URL, headers=auth_headers(impostor, empresa)).status_code == 403


def test_filtros_invalidos_responden_422(client, admin, empresa):
    for consulta in ("tipo=otro", "dias_estancado=0", "umbral_tasa_avance=101", "oportunidad_id=no-es-uuid"):
        assert client.get(f"{URL}?{consulta}", headers=auth_headers(admin, empresa)).status_code == 422


def test_el_contrato_declara_el_operation_id_y_la_respuesta_tipada(client):
    operacion = client.get("/openapi.json").json()["paths"][URL]["get"]
    assert operacion["operationId"] == "recruiting_manager_dashboard"
    esquema = operacion["responses"]["200"]["content"]["application/json"]["schema"]
    assert esquema == {"$ref": "#/components/schemas/ManagerDashboard"}


# --- Cálculos -------------------------------------------------------------------------------------------------------


def test_sin_externos_todo_es_cero_real(client, admin, empresa):
    datos = client.get(URL, headers=auth_headers(admin, empresa)).json()

    assert datos["externos"] == [] and datos["alertas"] == []
    assert datos["resumen"]["postulaciones"] == 0
    assert datos["resumen"]["tasa_avance"] is None  # sin base: no es un cero
    assert datos["resumen"]["revision"] == {"cantidad": 0, "promedio_dias": None, "mediana_dias": None}


def test_indicadores_del_externo(client, admin, empresa, datos, externo):
    busqueda = datos.busqueda(externo)
    datos.postulacion(
        busqueda,
        externo,
        etapa="Ingreso",
        movimientos=[
            ("Candidato", "Entrevista RRHH", 1),
            ("Entrevista RRHH", "Oferta", 5),
            ("Oferta", "Ingreso", 9),
        ],
    )
    datos.postulacion(
        busqueda,
        externo,
        etapa="Descartados",
        estado="Descartado",
        motivo="Sin skills",
        movimientos=[("Candidato", "Descartados", 3)],
    )
    datos.postulacion(busqueda, externo, etapa="Candidato", cambio=utc_now() - timedelta(days=30))
    interno = admin  # candidato cargado por el equipo interno en la búsqueda del externo: no le cuenta
    datos.postulacion(busqueda, interno, etapa="Oferta", movimientos=[("Candidato", "Oferta", 2)])

    cuerpo = client.get(URL, headers=auth_headers(admin, empresa)).json()
    resumen = cuerpo["resumen"]

    assert resumen["postulaciones"] == 3 and resumen["candidatos_unicos"] == 3
    assert (resumen["avanzaron"], resumen["tasa_avance"]) == (1, 33.3)
    assert (resumen["entrevista"], resumen["finales"], resumen["contratados"]) == (1, 1, 1)
    assert (resumen["descartados"], resumen["tasa_descartados"]) == (1, 33.3)
    assert resumen["estancados"] == 1
    assert resumen["revision"] == {"cantidad": 2, "promedio_dias": 2.0, "mediana_dias": 2.0}
    assert {e["etapa"]: e["cantidad"] for e in resumen["embudo"]} == {
        "Candidato": 3,
        "Screening": 0,
        "Entrevista RRHH": 1,
        "Entrevista Líder Dicsys": 0,
        "Validación Administración": 0,
        "Entrevista Cliente": 0,
        "Oferta": 1,
        "Examen Médico Preocupacional": 0,
        "Ingreso": 1,
    }
    assert resumen["motivos_descarte"] == [{"motivo": "Sin skills", "cantidad": 1}]
    assert resumen["evolucion"] == [{"periodo": "2025-01-06", "presentados": 3, "avanzaron": 1}]
    assert cuerpo["granularidad_evolucion"] == "dia"

    (fila,) = cuerpo["externos"]
    assert fila["usuario_id"] == str(externo.id) and fila["tipo"] == "Sin clasificar"
    assert fila["busquedas_asignadas"] == 1
    assert fila["cuadrante"] == "bajo_volumen_alta_tasa"  # 33,3 % >= 20 % de umbral, 3 < 10 postulaciones
    assert fila["por_busqueda"][0]["presentados"] == 3

    tiempos = cuerpo["tiempos"]
    assert tiempos["hasta_descarte"]["promedio_dias"] == 3.0
    assert tiempos["hasta_oferta"]["promedio_dias"] == 5.0
    assert tiempos["hasta_ingreso"]["promedio_dias"] == 9.0
    assert {(t["desde"], t["hasta"], t["promedio_dias"]) for t in tiempos["entre_etapas"]} == {
        ("Candidato", "Entrevista RRHH", 1.0),
        ("Entrevista RRHH", "Oferta", 4.0),
        ("Oferta", "Ingreso", 4.0),
        ("Candidato", "Descartados", 3.0),
    }
    assert len(tiempos["estancados"]) == 1 and tiempos["estancados"][0]["dias_sin_movimiento"] >= 30
    assert [(a["tipo"], a["severidad"]) for a in cuerpo["alertas"]] == [("sin_movimiento", "media")]


def test_alerta_de_volumen_con_baja_tasa_y_umbrales_configurables(client, admin, empresa, datos, externo):
    busqueda = datos.busqueda(externo)
    for _ in range(4):
        datos.postulacion(busqueda, externo, etapa="Candidato", cambio=utc_now())  # recién movidas: no están estancadas

    por_defecto = client.get(URL, headers=auth_headers(admin, empresa)).json()
    ajustado = client.get(f"{URL}?umbral_volumen=4&umbral_tasa_avance=50", headers=auth_headers(admin, empresa)).json()

    assert por_defecto["alertas"] == []  # 4 postulaciones: bajo el umbral de volumen de 10
    assert [(a["tipo"], a["severidad"]) for a in ajustado["alertas"]] == [("volumen_baja_tasa", "alta")]
    assert ajustado["externos"][0]["cuadrante"] == "alto_volumen_baja_tasa"
    assert ajustado["umbrales"]["umbral_volumen"] == 4


def test_filtra_por_fecha_de_presentacion_y_por_busqueda(client, admin, empresa, datos, externo):
    una = datos.busqueda(externo, "Una")
    otra = datos.busqueda(externo, "Otra")
    datos.postulacion(una, externo, etapa="Candidato")
    datos.postulacion(otra, externo, etapa="Candidato")
    cabecera = auth_headers(admin, empresa)

    assert client.get(f"{URL}?fecha_desde=2025-01-07", headers=cabecera).json()["resumen"]["postulaciones"] == 0
    assert client.get(f"{URL}?fecha_hasta=2025-01-06", headers=cabecera).json()["resumen"]["postulaciones"] == 2
    assert client.get(f"{URL}?oportunidad_id={una.id}", headers=cabecera).json()["resumen"]["postulaciones"] == 1
    assert client.get(f"{URL}?usuario_ids={uuid.uuid4()}", headers=cabecera).json()["externos"] == []


def test_solo_cuenta_la_empresa_activa(client, admin, empresa, data_factory, datos, externo):
    otra = data_factory.empresa()
    ajena = datos.busqueda(externo, empresa=otra)
    datos.postulacion(ajena, externo, etapa="Candidato")

    assert client.get(URL, headers=auth_headers(admin, empresa)).json()["resumen"]["postulaciones"] == 0


def test_un_candidato_en_blacklist_no_figura_como_estancado_pero_conserva_su_historial(
    client, admin, empresa, db_session, datos, externo
):
    """Estancado es un indicador operativo: un bloqueado no es una postulación abierta. Lo histórico (postulaciones)
    no cambia, y al reactivarlo vuelve a contar como estancado."""
    busqueda = datos.busqueda(externo)
    candidato = datos.postulacion(busqueda, externo, etapa="Candidato", cambio=utc_now() - timedelta(days=30))

    def indicadores():
        cuerpo = client.get(URL, headers=auth_headers(admin, empresa)).json()
        return cuerpo["resumen"]["postulaciones"], cuerpo["resumen"]["estancados"], len(cuerpo["tiempos"]["estancados"])

    assert indicadores() == (1, 1, 1)
    candidato.is_blacklist = True
    db_session.flush()
    assert indicadores() == (1, 0, 0)
    candidato.is_blacklist = False
    db_session.flush()
    assert indicadores() == (1, 1, 1)


# --- Filtros generales: período, área y seniority (los mismos del dashboard de métricas) ------------------------------------


def _postulaciones(client, admin, empresa, **filtros):
    respuesta = client.get(URL, params=filtros, headers=auth_headers(admin, empresa))
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


@pytest.fixture
def con_dos_años(datos, externo):
    """Una postulación presentada en enero de 2025 y otra en enero de 2026, en búsquedas de distinta área y seniority."""
    tecnologia = datos.busqueda(externo, "Dev", area="Tecnologia", seniority="Senior")
    calidad = datos.busqueda(externo, "QA", area="Calidad", seniority="Junior")
    datos.postulacion(tecnologia, externo, etapa="Candidato")
    datos.postulacion(calidad, externo, etapa="Candidato", presentado=datetime(2026, 1, 6, 12))
    return tecnologia, calidad


@pytest.mark.parametrize(
    "periodo, esperadas",
    [
        ("2025-01", 1),  # un mes
        ("2025-T1", 1),  # un trimestre
        ("2025", 1),  # un año
        ("2026-T1", 1),
        ("2025-02", 0),
        ("todos-01", 2),  # enero de todos los años (antes traía todo el historial sin mirar el mes)
        ("todos-02", 0),
        ("todos-T1", 2),
        ("todos-T2", 0),
        ("todos", 2),
    ],
)
def test_el_periodo_del_equipo_externo_es_el_mismo_del_dashboard(client, admin, empresa, con_dos_años, periodo, esperadas):
    assert _postulaciones(client, admin, empresa, periodo=periodo)["resumen"]["postulaciones"] == esperadas


def test_area_y_seniority_filtran_el_equipo_externo_sin_distinguir_mayusculas_ni_tildes(client, admin, empresa, con_dos_años):
    assert _postulaciones(client, admin, empresa, area="  TECNOLOGÍA ")["resumen"]["postulaciones"] == 1
    assert _postulaciones(client, admin, empresa, area="Calidad")["resumen"]["postulaciones"] == 1
    assert _postulaciones(client, admin, empresa, area="Marketing")["resumen"]["postulaciones"] == 0
    assert _postulaciones(client, admin, empresa, seniority="senior")["resumen"]["postulaciones"] == 1
    assert _postulaciones(client, admin, empresa, seniority="Junior")["resumen"]["postulaciones"] == 1
    assert _postulaciones(client, admin, empresa, area="Calidad", seniority="Senior")["resumen"]["postulaciones"] == 0


def test_los_tres_filtros_se_combinan_y_se_devuelven(client, admin, empresa, con_dos_años):
    cuerpo = _postulaciones(client, admin, empresa, periodo="todos-01", area="Tecnologia", seniority="Senior")
    assert cuerpo["resumen"]["postulaciones"] == 1
    assert cuerpo["filtros"]["periodo"] == "TODOS-01" and cuerpo["filtros"]["area"] == "Tecnologia"
    # el área solo se toma de la búsqueda: no se mezclan postulaciones de otra área aunque el período coincida
    assert _postulaciones(client, admin, empresa, periodo="2026-01", area="Tecnologia")["resumen"]["postulaciones"] == 0


def test_las_busquedas_asignadas_tambien_respetan_area_y_seniority(client, admin, empresa, con_dos_años, externo):
    cuerpo = _postulaciones(client, admin, empresa, area="Tecnologia")
    assert [e["busquedas_asignadas"] for e in cuerpo["externos"]] == [1]
    # un externo sin nada en esa área deja de figurar (no queda en ceros por otro filtro)
    assert _postulaciones(client, admin, empresa, area="Marketing")["externos"] == []


def test_los_filtros_no_cruzan_empresas(client, db_session, admin, empresa, data_factory, externo):
    otra = data_factory.empresa()
    ajeno = data_factory.usuario()
    ajena = Datos(db_session, otra)
    busqueda = ajena.busqueda(ajeno, "Ajena", area="Tecnologia", seniority="Senior")
    ajena.postulacion(busqueda, ajeno, etapa="Candidato")
    propia = Datos(db_session, empresa).busqueda(externo, "Propia", area="Tecnologia", seniority="Senior")
    Datos(db_session, empresa).postulacion(propia, externo, etapa="Candidato")

    cuerpo = _postulaciones(client, admin, empresa, periodo="2025-01", area="Tecnologia", seniority="Senior")

    assert cuerpo["resumen"]["postulaciones"] == 1
    assert [e["usuario_id"] for e in cuerpo["externos"]] == [str(externo.id)]


@pytest.mark.parametrize("periodo", ["2025-13", "todos-00", "2025-T5", "nov"])
def test_un_periodo_invalido_del_equipo_externo_responde_422(client, admin, empresa, periodo):
    assert client.get(URL, params={"periodo": periodo}, headers=auth_headers(admin, empresa)).status_code == 422
