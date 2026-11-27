"""Menú lateral (core/base.html): un ítem con una ruta que no existe en Flask se omite, sin un 500 en toda la página."""

import re

import pytest

PAGINA = "/recruiting/dashboard/actividad"  # una pantalla Jinja con el menú lateral


def _item(codigo, nombre, ruta, items=None):
    return {"codigo": codigo, "nombre": nombre, "icono": "circle", "ruta": ruta, "items": items or []}


RECRUITING = {
    "codigo": "recruiting",
    "nombre": "Recruiting",
    "icono": "user-check",
    "items": [
        _item("candidatos", "Candidatos", "recruiting.candidatos"),
        _item("oportunidades", "Búsquedas", "recruiting.oportunidades"),
        _item("gestion_busquedas", "Pipeline", "recruiting.gestion_busquedas"),
        _item("parametros", "Parámetros", "recruiting.parametros"),
        _item("blacklist", "Blacklist", "recruiting.blacklist"),
        _item("fantasma", "PantallaFantasma", "recruiting.no_existe"),
    ],
}

URLS_RECRUITING = {
    "/recruiting/candidatos": "/v2/recruiting/candidatos",
    "/recruiting/oportunidades": "/v2/recruiting/oportunidades",
    "/recruiting/asignar-candidato": "/v2/recruiting/gestion-busquedas",
    "/recruiting/parametros": "/v2/recruiting/parametros",
    "/recruiting/blacklist": "/v2/recruiting/blacklist",
}


def _pagina(frontend_client, fake_api, menus):
    fake_api.respond("GET", "/menus", {"items": menus})
    # Actividad y avisos pide sus datos: con un error se dibuja igual, con el menú lateral (lo que se prueba acá)
    fake_api.respond("GET", "/recruiting/dashboard", {"detail": "sin datos"}, 500)
    with frontend_client.session_transaction() as session:
        session["token"] = "test-token"
        session["user"] = {"id": "user-id", "email": "dev@example.com", "nombre": "Dev", "rol": "admin"}
    return frontend_client.get(PAGINA)


@pytest.mark.frontend
@pytest.mark.smoke
def test_una_ruta_inexistente_no_da_500_y_solo_se_omite_ese_item(frontend_client, fake_api):
    respuesta = _pagina(frontend_client, fake_api, [RECRUITING])

    assert respuesta.status_code == 200
    html = respuesta.get_data(as_text=True)
    assert "PantallaFantasma" not in html
    for nombre in ("Candidatos", "Búsquedas", "Pipeline", "Parámetros", "Blacklist"):
        assert f'<span class="text-sm font-medium">{nombre}</span>' in html
    # Los demás enlaces siguen llevando a su pantalla Vue
    for url, destino in URLS_RECRUITING.items():
        assert f'href="{url}"' in html
        siguiente = frontend_client.get(url)
        assert siguiente.status_code == 302 and siguiente.headers["Location"].endswith(destino), url


@pytest.mark.frontend
@pytest.mark.smoke
def test_submenus_y_modulos_sin_items_validos_no_se_muestran(frontend_client, fake_api):
    padre_vacio = _item("padre", "PadreSinHijosValidos", None, [_item("h", "HijoRoto", "x.no_existe")])
    padre_con_ruta_rota = _item("rotulo", "RotuloConRutaRota", "x.tampoco", [_item("ok", "HijoValido", "recruiting.candidatos")])
    modulo_roto = {"codigo": "mod_roto", "nombre": "ModuloRoto", "icono": "box", "items": [_item("r", "SoloRoto", "x.roto")]}
    con_submenus = {"codigo": "mod_sub", "nombre": "ModuloConSubmenus", "icono": "box", "items": [padre_vacio, padre_con_ruta_rota]}

    respuesta = _pagina(frontend_client, fake_api, [RECRUITING, con_submenus, modulo_roto])

    assert respuesta.status_code == 200
    html = respuesta.get_data(as_text=True)
    for oculto in ("PadreSinHijosValidos", "HijoRoto", "ModuloRoto", "SoloRoto"):
        assert oculto not in html, oculto
    # Un padre con ruta rota y un hijo válido queda como rótulo (sin enlace propio) con su hijo
    assert "ModuloConSubmenus" in html and "RotuloConRutaRota" in html and "HijoValido" in html
    assert not re.search(r'<a href="[^"]*"[^>]*>\s*<i[^>]*></i>\s*<span[^>]*>RotuloConRutaRota', html)


@pytest.mark.frontend
@pytest.mark.smoke
def test_el_filtro_conserva_los_items_proximos_y_lo_que_manda_el_backend(frontend_client):
    filtro = frontend_client.application.jinja_env.filters["menu_navegable"]
    proximo = _item("prox", "Próximo", None)
    sin_items = {"codigo": "vacio", "nombre": "Vacio", "icono": None, "items": []}

    assert filtro([{**RECRUITING, "items": [proximo, RECRUITING["items"][0]]}, sin_items]) == [
        {**RECRUITING, "items": [proximo, RECRUITING["items"][0]]},
        sin_items,
    ]
    # Sin el ítem en la respuesta del backend (grupo sin permiso), no hay nada que mostrar: el filtro no agrega nada
    sin_blacklist = {**RECRUITING, "items": RECRUITING["items"][:4]}
    assert filtro([sin_blacklist]) == [sin_blacklist]
