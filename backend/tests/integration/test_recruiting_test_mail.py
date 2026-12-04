"""POST /recruiting/test-mail (botón temporal «Enviar mail» de Candidatos): manda a MAIL_DESTINATARIO_PRUEBA el mail de
cambio de etapa a Entrevista RRHH con datos de ejemplo, con el mismo asunto, formato y firma que la plantilla real."""

import uuid

import pytest

from backend.core.config import settings
from backend.modules.recruiting.emails import ASUNTO_ENTREVISTA_RRHH
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

URL = "/api/v1/recruiting/test-mail"
PERMISOS = ["recruiting", "recruiting.candidatos"]
PRUEBA = "prueba@dicsys.ai"


@pytest.fixture
def headers(data_factory):
    empresa = data_factory.empresa()
    usuario = data_factory.usuario(nombre="Rita", apellido="Recruiter")
    grupo = data_factory.grupo(nombre=f"Recruiting {uuid.uuid4().hex[:6]}")
    data_factory.permisos(grupo, PERMISOS)
    data_factory.asignar_empresa(usuario, empresa)
    data_factory.asignar_grupo(usuario, grupo, empresa)
    return auth_headers(usuario, empresa)


def test_manda_el_mail_de_ejemplo_a_la_casilla_de_prueba(client, headers, fake_email, monkeypatch):
    monkeypatch.setattr(settings, "mail_destinatario_prueba", PRUEBA)

    respuesta = client.post(URL, headers=headers)

    assert respuesta.status_code == 200
    assert respuesta.json() == {"message": f"Mail de ejemplo enviado a {PRUEBA}"}
    [mail] = fake_email.messages
    assert mail["to"] == PRUEBA and mail["subject"] == ASUNTO_ENTREVISTA_RRHH
    assert ASUNTO_ENTREVISTA_RRHH == "Dicsys | Avanzaste a la etapa de Entrevista con RRHH"
    assert "Juan Pérez" in mail["html"] and "Desarrollador .NET Senior" in mail["html"]
    assert "Equipo de Talento – Dicsys" in mail["html"]
    assert "[PRUEBA] Este mail iba dirigido a:" in mail["html"]


def test_sin_destinatario_de_prueba_responde_400_y_no_manda(client, headers, fake_email, monkeypatch):
    monkeypatch.setattr(settings, "mail_destinatario_prueba", "")

    respuesta = client.post(URL, headers=headers)

    assert respuesta.status_code == 400 and "MAIL_DESTINATARIO_PRUEBA" in respuesta.json()["detail"]
    assert fake_email.messages == []


def test_si_el_envio_falla_responde_500_con_el_motivo(client, headers, fake_email, monkeypatch):
    monkeypatch.setattr(settings, "mail_destinatario_prueba", PRUEBA)

    def falla(**kwargs):
        raise RuntimeError("SMTP caido")

    monkeypatch.setattr(fake_email, "send", falla)

    respuesta = client.post(URL, headers=headers)

    assert respuesta.status_code == 500 and "SMTP caido" in respuesta.json()["detail"]


def test_sin_el_permiso_de_candidatos_responde_403(client, data_factory, fake_email, monkeypatch):
    monkeypatch.setattr(settings, "mail_destinatario_prueba", PRUEBA)
    empresa = data_factory.empresa()
    usuario = data_factory.usuario(nombre="Sin", apellido="Permiso")
    grupo = data_factory.grupo(nombre=f"Solo modulo {uuid.uuid4().hex[:6]}")
    data_factory.permisos(grupo, ["recruiting"])
    data_factory.asignar_empresa(usuario, empresa)
    data_factory.asignar_grupo(usuario, grupo, empresa)

    respuesta = client.post(URL, headers=auth_headers(usuario, empresa))

    assert respuesta.status_code == 403
    assert fake_email.messages == []


def test_exige_usuario_logueado(client, fake_email, monkeypatch):
    monkeypatch.setattr(settings, "mail_destinatario_prueba", PRUEBA)

    respuesta = client.post(URL)

    assert respuesta.status_code in (401, 403)
    assert fake_email.messages == []
