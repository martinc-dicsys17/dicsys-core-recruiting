"""El proxy /api/v1 de Flask entrega las descargas del backend con su nombre de archivo (currícula del candidato)."""

import httpx
import pytest

from app import create_app

pytestmark = [pytest.mark.frontend]

PDF = b"%PDF-1.7\n%contenido binario \xff\xfe\n"
DISPOSICION = "attachment; filename=\"Curriculum - Jose Munoz.pdf\"; filename*=UTF-8''Curriculum%20-%20Jos%C3%A9%20Mu%C3%B1oz.pdf"


def test_el_proxy_conserva_el_pdf_y_su_content_disposition(monkeypatch):
    def backend(peticion):
        assert peticion.url.path == "/api/v1/recruiting/candidatos/abc/curriculum"
        return httpx.Response(
            200, content=PDF, headers={"Content-Type": "application/pdf", "Content-Disposition": DISPOSICION}
        )

    client_http = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client_http(transport=httpx.MockTransport(backend), **kwargs))
    app = create_app(config={"TESTING": True, "SECRET_KEY": "frontend-test-secret", "API_URL": "http://backend.test"})

    respuesta = app.test_client().get("/api/v1/recruiting/candidatos/abc/curriculum")

    assert respuesta.status_code == 200
    assert respuesta.content_type == "application/pdf"
    assert respuesta.headers["Content-Disposition"] == DISPOSICION
    assert respuesta.data == PDF


def test_la_curricula_espera_mas_que_el_resto_de_la_api(monkeypatch):
    """La currícula puede pasar por el OCR del CV adjunto: el proxy no la corta a los 10 s del resto."""
    esperas = []
    client_http = httpx.Client

    def cliente(**kwargs):
        esperas.append(kwargs.get("timeout"))
        return client_http(transport=httpx.MockTransport(lambda _p: httpx.Response(200, json={})), **kwargs)

    monkeypatch.setattr(httpx, "Client", cliente)
    app = create_app(config={"TESTING": True, "SECRET_KEY": "frontend-test-secret", "API_URL": "http://backend.test"})
    app.test_client().get("/api/v1/recruiting/candidatos/abc/curriculum")
    app.test_client().get("/api/v1/recruiting/candidatos/abc")

    assert esperas == [120.0, 10.0]
