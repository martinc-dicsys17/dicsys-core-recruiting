import json
import re

import pytest

from modulos.vue_app import app_module as vue_app

INDICE_COMPILADO = (
    '<!doctype html><html><body><div id="app"></div>'
    f'{vue_app.MARCADOR_BOOTSTRAP}</body></html>'
)

MENUS = {
    "items": [
        {
            "codigo": "recruiting",
            "nombre": "Recruiting",
            "icono": "user-check",
            "items": [
                {"codigo": "candidatos", "nombre": "Candidatos", "icono": "users", "ruta": "recruiting.candidatos", "items": []},
                {"codigo": "blacklist", "nombre": "Blacklist", "icono": "user-x", "ruta": "recruiting.blacklist", "items": []},
            ],
        }
    ]
}


def _iniciar_sesion(client):
    with client.session_transaction() as session:
        session["token"] = "test-token"
        session["user"] = {"id": "user-id", "email": "dev@example.com", "nombre": "Dev", "rol": "admin"}


@pytest.mark.frontend
@pytest.mark.smoke
def test_la_spa_vue_exige_sesion(frontend_client):
    response = frontend_client.get("/v2/recruiting/blacklist")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


@pytest.mark.frontend
@pytest.mark.smoke
def test_la_spa_vue_se_sirve_con_los_datos_de_la_sesion(frontend_client, fake_api, monkeypatch):
    monkeypatch.setattr(vue_app, "_leer_indice", lambda: INDICE_COMPILADO)
    fake_api.respond("GET", "/menus", MENUS)
    _iniciar_sesion(frontend_client)

    response = frontend_client.get("/v2/recruiting/blacklist")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '<div id="app"></div>' in html
    bloque = re.search(r'<script id="dicsys-bootstrap" type="application/json">(.*?)</script>', html, re.S)
    datos = json.loads(bloque.group(1))
    assert datos["origen"] == "servidor"
    assert datos["usuario"]["email"] == "dev@example.com"
    items = datos["menus"][0]["items"]
    assert {"nombre": "Candidatos", "icono": "users", "url": "/recruiting/candidatos", "vue": False} in items
    # Blacklist es un ítem del registry con permiso propio (ya no se agrega a todos como pantalla Vue suelta)
    assert {"nombre": "Blacklist", "icono": "user-x", "url": "/recruiting/blacklist", "vue": False} in items
    assert [i["nombre"] for i in items].count("Blacklist") == 1


@pytest.mark.frontend
@pytest.mark.smoke
def test_la_spa_vue_avisa_si_no_esta_compilada(frontend_client, monkeypatch):
    monkeypatch.setattr(vue_app, "_leer_indice", lambda: None)
    _iniciar_sesion(frontend_client)

    response = frontend_client.get("/v2/recruiting/blacklist")

    assert response.status_code == 503
    assert "npm run build" in response.get_data(as_text=True)


@pytest.mark.frontend
@pytest.mark.smoke
def test_el_menu_actual_muestra_el_acceso_vue_sin_alterar_los_items_existentes(frontend_client, fake_api):
    fake_api.respond("GET", "/menus", MENUS)
    _iniciar_sesion(frontend_client)

    # Una pantalla que sigue siendo Jinja (Actividad y avisos); con un error de sus datos se dibuja igual, con el menú
    fake_api.respond("GET", "/recruiting/dashboard", {"detail": "sin datos"}, 500)
    html = frontend_client.get("/recruiting/dashboard/actividad").get_data(as_text=True)

    assert 'href="/recruiting/candidatos"' in html
    assert 'href="/v2/recruiting/blacklist"' not in html
    acceso = re.search(r'<a href="/recruiting/blacklist"(.*?)>.*?Blacklist.*?</a>', html, re.S)
    candidatos = re.search(r'<a href="/recruiting/candidatos"(.*?)>', html, re.S)
    # Ítem del registry como Candidatos, Búsquedas, Pipeline y Parámetros: se dibuja igual que ellos
    assert acceso and acceso.group(1) == candidatos.group(1)


@pytest.mark.frontend
@pytest.mark.smoke
def test_el_menu_oculta_blacklist_si_el_grupo_no_tiene_el_item(frontend_client, fake_api):
    """El menú lo arma el backend (GET /menus) según los permisos del grupo: sin el ítem, no hay acceso a Blacklist."""
    fake_api.respond("GET", "/menus", {"items": [{**MENUS["items"][0], "items": MENUS["items"][0]["items"][:1]}]})
    _iniciar_sesion(frontend_client)
    fake_api.respond("GET", "/recruiting/dashboard", {"detail": "sin datos"}, 500)

    html = frontend_client.get("/recruiting/dashboard/actividad").get_data(as_text=True)

    assert 'href="/recruiting/candidatos"' in html
    assert "/recruiting/blacklist" not in html


@pytest.mark.frontend
@pytest.mark.smoke
@pytest.mark.parametrize("ruta", ["/v2/recruiting/blacklist", "/recruiting/blacklist"])
def test_blacklist_exige_su_item_en_el_acceso_directo(frontend_client, fake_api, monkeypatch, ruta):
    monkeypatch.setattr(vue_app, "_leer_indice", lambda: INDICE_COMPILADO)
    assert frontend_client.get(ruta).status_code == 302  # sin sesion: al login

    fake_api.respond("GET", "/menus", {"items": []})
    fake_api.respond("GET", "/permisos/mis-permisos", {"permisos": {"recruiting": True, "recruiting.candidatos": True}})
    with frontend_client.session_transaction() as session:
        session["token"] = "test-token"
        session["user"] = {"id": "user-id", "email": "user@example.com", "nombre": "Test", "rol": "usuario"}
    assert frontend_client.get(ruta).status_code == 403

    fake_api.respond("GET", "/permisos/mis-permisos", {"permisos": {"recruiting": True, "recruiting.blacklist": True}})
    respuesta = frontend_client.get(ruta)
    if ruta.startswith("/v2"):
        assert respuesta.status_code == 200
    else:
        assert respuesta.status_code == 302 and respuesta.headers["Location"].endswith("/v2/recruiting/blacklist")


@pytest.mark.frontend
@pytest.mark.smoke
def test_el_compilado_versionado_esta_completo_y_flask_lo_sirve(frontend_client, fake_api):
    """El despliegue no compila Vue: frontend/static/vue debe venir en el repositorio con todos sus recursos."""
    with frontend_client.application.app_context():
        indice = vue_app._leer_indice()
    assert indice is not None and vue_app.MARCADOR_BOOTSTRAP in indice

    recursos = re.findall(r'(?:src|href)="(/static/vue/[^"]+)"', indice)
    assert any(r.endswith(".js") for r in recursos) and any(r.endswith(".css") for r in recursos)
    for recurso in recursos:
        respuesta = frontend_client.get(recurso)
        assert respuesta.status_code == 200, recurso
        respuesta.close()


@pytest.mark.parametrize(
    "ruta",
    [
        "/v2/recruiting/candidatos/nuevo",
        "/v2/recruiting/candidatos",
        "/v2/recruiting/candidatos/11111111-1111-1111-1111-111111111111",
    ],
)
def test_candidatos_vue_exige_el_item_candidatos_en_el_acceso_directo(frontend_client, fake_api, ruta):
    """Candidatos y Nuevo Candidato respetan el permiso de la URL original; el resto de /v2 sigue pidiendo solo sesion."""
    assert frontend_client.get(ruta).status_code == 302  # sin sesion: al login

    fake_api.respond("GET", "/menus", {"items": []})
    fake_api.respond("GET", "/permisos/mis-permisos", {"permisos": {"recruiting": True, "recruiting.dashboard": True}})
    with frontend_client.session_transaction() as session:
        session["token"] = "test-token"
        session["user"] = {"id": "user-id", "email": "user@example.com", "nombre": "Test", "rol": "usuario"}
    assert frontend_client.get(ruta).status_code == 403
    assert frontend_client.get("/v2/recruiting/dashboard").status_code == 200  # el host general no cambia

    fake_api.respond("GET", "/permisos/mis-permisos", {"permisos": {"recruiting": True, "recruiting.candidatos": True}})
    assert frontend_client.get(ruta).status_code == 200
