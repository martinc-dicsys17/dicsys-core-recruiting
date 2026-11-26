"""Recruiting → Dashboard: el ítem abre el Dashboard de métricas (pantalla Vue) para todos los perfiles salvo
admin@admin.com, que sigue en su Manager Dashboard. El Dashboard anterior (/recruiting/dashboard/actividad) renderiza
lo que devuelve GET /recruiting/dashboard y muestra el error sin datos inventados."""

from urllib.parse import parse_qs, urlsplit

import pytest

from modulos.vue_app import app_module as vue_app

pytestmark = [pytest.mark.frontend]

ACTIVIDAD = "/recruiting/dashboard/actividad"
METRICAS_VUE = "/v2/recruiting/dashboard"
MANAGER = "/recruiting/dashboard/manager"
INDICE_COMPILADO = f'<!doctype html><html><body><div id="app"></div>{vue_app.MARCADOR_BOOTSTRAP}</body></html>'

DASHBOARD = {
    "kpis": {
        "busquedas_activas": 4,
        "total_candidatos": 25,
        "postulaciones_en_proceso": 7,
        "skills_catalogo": 140,
        "habilidades_catalogo": 12,
    },
    "avisos": [
        {
            "id": "sin_cands_b-1",
            "tipo": "busqueda_sin_candidatos",
            "titulo": "Búsqueda sin postulantes: Backend Python",
            "descripcion": "La búsqueda para ACME no tiene candidatos asignados en el embudo.",
            "tiempo": "3 días abierta",
            "icono": "alert-triangle",
            "color": "amber",
            "enlace": "/recruiting/oportunidades/b-1",
            "created_at": "2026-11-10T12:00:00",
        },
        {
            "id": "t-1",
            "tipo": "transicion",
            "titulo": "Cambio de etapa: Ana Perez",
            "descripcion": "Pasó a 'Entrevista'",
            "tiempo": "09/11 12:05",
            "icono": "arrow-right-circle",
            "color": "primary",
            "enlace": "/recruiting/candidatos/c-1",
            "created_at": "2026-11-09T15:05:00",
        },
    ],
    "resumen_operativo": {"tasa_candidatos_proceso": 28.0, "busquedas_totales": 9},
}


def _sesion(client, fake_api, *permisos, rol="usuario", email="user@example.com"):
    with client.session_transaction() as session:
        session["token"] = "test-token"
        session["user"] = {"id": "user-id", "email": email, "nombre": "Test", "rol": rol}
        session["empresa_nombre"] = "Dicsys.AI"
    fake_api.respond("GET", "/permisos/mis-permisos", {"permisos": {p: True for p in permisos}})
    fake_api.respond("GET", "/menus", {"items": []})


# --- El ítem del menú: Dashboard de métricas para todos, Manager Dashboard para admin@admin.com -----------------------


@pytest.mark.parametrize("ruta", ["/recruiting/", "/recruiting/dashboard"])
def test_el_item_abre_el_dashboard_de_metricas(frontend_client, fake_api, ruta):
    _sesion(frontend_client, fake_api, "recruiting", "recruiting.dashboard")

    respuesta = frontend_client.get(ruta)

    assert respuesta.status_code == 302 and respuesta.headers["Location"].endswith(METRICAS_VUE)
    assert not any(c["endpoint"] == "/recruiting/dashboard" for c in fake_api.calls)  # los datos los pide la pantalla


def test_la_redireccion_conserva_los_filtros_de_la_url(frontend_client, fake_api):
    _sesion(frontend_client, fake_api, "recruiting", "recruiting.dashboard")

    destino = urlsplit(
        frontend_client.get(
            "/recruiting/dashboard?periodo=2026-T4&area=Operaciones+%2F+IT&vista=gerencial&_anchor=x"
        ).headers["Location"]
    )

    assert destino.path == METRICAS_VUE
    assert parse_qs(destino.query) == {
        "periodo": ["2026-T4"],
        "area": ["Operaciones / IT"],
        "vista": ["gerencial"],
    }


def test_el_enlace_de_la_notificacion_de_cv_duplicado_abre_la_revision_en_actividad(frontend_client, fake_api):
    """La campana enlaza a /recruiting/dashboard?duplicado=<caso>: la revisión de duplicados sigue en Actividad y avisos,
    que abre el caso con ese parámetro (también para las notificaciones ya enviadas)."""
    _sesion(frontend_client, fake_api, "recruiting", "recruiting.dashboard")
    fake_api.respond("GET", "/recruiting/dashboard", DASHBOARD)

    respuesta = frontend_client.get("/recruiting/dashboard?duplicado=caso-1")
    destino = urlsplit(respuesta.headers["Location"])

    assert respuesta.status_code == 302 and destino.path == ACTIVIDAD
    assert parse_qs(destino.query) == {"duplicado": ["caso-1"]}
    assert frontend_client.get(f"{ACTIVIDAD}?duplicado=caso-1").status_code == 200


@pytest.mark.parametrize("rol,permisos", [("usuario", ("recruiting", "recruiting.dashboard")), ("admin", ())])
def test_los_perfiles_con_el_item_y_los_otros_administradores_ven_las_metricas(
    frontend_client, fake_api, monkeypatch, rol, permisos
):
    monkeypatch.setattr(vue_app, "_leer_indice", lambda: INDICE_COMPILADO)
    _sesion(frontend_client, fake_api, *permisos, rol=rol, email="otro.admin@example.com")

    assert frontend_client.get("/recruiting/dashboard").headers["Location"].endswith(METRICAS_VUE)
    assert frontend_client.get(METRICAS_VUE).status_code == 200


@pytest.mark.parametrize("ruta", ["/recruiting/", "/recruiting/dashboard", ACTIVIDAD, METRICAS_VUE])
def test_admin_admin_com_sigue_en_su_manager_dashboard(frontend_client, fake_api, ruta):
    _sesion(frontend_client, fake_api, rol="admin", email="admin@admin.com")

    respuesta = frontend_client.get(ruta)

    assert respuesta.status_code == 302 and respuesta.headers["Location"].endswith(MANAGER)
    assert frontend_client.get(MANAGER).status_code == 200


@pytest.mark.parametrize("ruta", ["/recruiting/dashboard", ACTIVIDAD, METRICAS_VUE])
def test_sin_el_permiso_del_item_no_entra(frontend_client, fake_api, ruta):
    _sesion(frontend_client, fake_api, "recruiting", "recruiting.candidatos")

    respuesta = frontend_client.get(ruta)

    assert respuesta.status_code == 403
    assert not any(c["endpoint"] == "/recruiting/dashboard" for c in fake_api.calls)


@pytest.mark.parametrize("ruta", ["/recruiting/dashboard", ACTIVIDAD, METRICAS_VUE])
def test_sin_sesion_va_al_login(frontend_client, ruta):
    respuesta = frontend_client.get(ruta)

    assert respuesta.status_code == 302 and respuesta.headers["Location"].endswith("/login")


# --- Actividad y avisos (el Dashboard anterior) ------------------------------------------------------------------------


def test_muestra_los_indicadores_el_resumen_y_los_avisos(frontend_client, fake_api):
    _sesion(frontend_client, fake_api, "recruiting", "recruiting.dashboard")
    fake_api.respond("GET", "/recruiting/dashboard", DASHBOARD)

    respuesta = frontend_client.get(ACTIVIDAD)
    html = respuesta.get_data(as_text=True)

    assert respuesta.status_code == 200
    assert 'data-testid="volver-metricas"' in html and 'href="/v2/recruiting/dashboard"' in html
    for clave, valor in DASHBOARD["kpis"].items():
        assert f'data-testid="kpi-{clave}-valor">{valor}<' in html
    assert 'data-testid="resumen-tasa">28.0%<' in html
    assert 'data-testid="resumen-busquedas-totales">9<' in html
    assert "2 alertas" in html
    assert "Búsqueda sin postulantes: Backend Python" in html and "3 días abierta" in html
    assert "Cambio de etapa: Ana Perez" in html and "09/11 12:05" in html
    assert "140 skills en BD" in html and "Dicsys.AI" in html
    assert {"method": "GET", "endpoint": "/recruiting/dashboard", "data": None, "token": "test-token"} in fake_api.calls


def test_sin_avisos_muestra_el_estado_vacio(frontend_client, fake_api):
    _sesion(frontend_client, fake_api, "recruiting", "recruiting.dashboard")
    fake_api.respond("GET", "/recruiting/dashboard", {**DASHBOARD, "avisos": []})

    html = frontend_client.get(ACTIVIDAD).get_data(as_text=True)

    assert 'data-testid="avisos-vacio"' in html and "0 alertas" in html


def test_si_la_api_falla_muestra_el_error_sin_ceros(frontend_client, fake_api):
    _sesion(frontend_client, fake_api, "recruiting", "recruiting.dashboard")
    fake_api.respond("GET", "/recruiting/dashboard", {"detail": "No tenés acceso a 'dashboard'"}, 403)

    html = frontend_client.get(ACTIVIDAD).get_data(as_text=True)

    assert 'data-testid="dashboard-error"' in html and "No tenés acceso a &#39;dashboard&#39;" in html
    assert 'data-testid="kpi-' not in html
