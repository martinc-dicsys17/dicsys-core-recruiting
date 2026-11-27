"""Recruiting → Manager Dashboard: es la pantalla del Dashboard de Recruiting para el rol Administrador de Dicsys Core
(la API decide por el rol). Su URL vieja redirige al Dashboard, y su análisis de usuarios externos es una sección de esa
pantalla, con la misma API (GET /api/v1/recruiting/manager-dashboard, que exige el rol Administrador)."""

import pytest

pytestmark = [pytest.mark.frontend]

MANAGER = "/recruiting/dashboard/manager"


def _sesion(client, fake_api, *permisos, rol="usuario", email="user@example.com"):
    with client.session_transaction() as session:
        session["token"] = "test-token"
        session["user"] = {"id": "user-id", "email": email, "nombre": "Test", "rol": rol}
        session["empresa_nombre"] = "Dicsys.AI"
    fake_api.respond("GET", "/permisos/mis-permisos", {"permisos": {p: True for p in permisos}})
    fake_api.respond("GET", "/menus", {"items": []})


@pytest.mark.parametrize(
    "rol,email,permisos",
    [
        ("admin", "cualquier.admin@example.com", ()),
        ("usuario", "user@example.com", ("recruiting", "recruiting.dashboard")),
    ],
)
def test_la_url_del_manager_dashboard_redirige_al_dashboard(frontend_client, fake_api, rol, email, permisos):
    _sesion(frontend_client, fake_api, *permisos, rol=rol, email=email)

    respuesta = frontend_client.get(MANAGER)

    assert respuesta.status_code == 302 and respuesta.headers["Location"].endswith("/recruiting/dashboard")
    assert "managerDashboard" not in respuesta.get_data(as_text=True)


def test_el_proxy_del_manager_dashboard_ya_no_existe(frontend_client, fake_api):
    """La pantalla Vue pide el análisis de externos por el proxy general /api/v1."""
    _sesion(frontend_client, fake_api, rol="admin", email="cualquier.admin@example.com")
    assert frontend_client.get(MANAGER + "/datos").status_code == 404


def test_sin_el_item_no_entra(frontend_client, fake_api):
    _sesion(frontend_client, fake_api, "recruiting", "recruiting.candidatos")
    assert frontend_client.get(MANAGER).status_code == 403
