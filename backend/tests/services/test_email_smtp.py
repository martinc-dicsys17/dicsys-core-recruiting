"""EmailService por SMTP (smtp.gmail.com:587, STARTTLS): arma el mensaje, autentica y traduce los errores a 500."""

import smtplib

import pytest
from fastapi import HTTPException

from backend.core.email import EmailService


class SmtpFalso:
    """Reemplaza smtplib.SMTP: registra lo que el servicio le pide, sin red."""

    instancias = []
    error_al_autenticar = None

    def __init__(self, host, port, timeout=None):
        self.host, self.port, self.timeout = host, port, timeout
        self.pasos, self.enviado = [], None
        SmtpFalso.instancias.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self):
        self.pasos.append("starttls")

    def auth_plain(self, challenge=None):
        return ""

    def auth(self, mecanismo, funcion, initial_response_ok=True):
        if SmtpFalso.error_al_autenticar:
            raise SmtpFalso.error_al_autenticar
        self.pasos.append(f"auth:{mecanismo}:{self.user}")

    def send_message(self, mensaje):
        self.enviado = mensaje
        return {}


@pytest.fixture
def smtp_falso(monkeypatch):
    SmtpFalso.instancias, SmtpFalso.error_al_autenticar = [], None
    monkeypatch.setattr(smtplib, "SMTP", SmtpFalso)
    return SmtpFalso


def _servicio():
    servicio = EmailService()
    servicio.configure("smtp.gmail.com", 587, "envio@dicsys.ai", "clave-de-aplicacion", "envio@dicsys.ai")
    return servicio


def test_envia_con_starttls_autentica_y_manda_texto_y_html(smtp_falso):
    resultado = _servicio().send("destino@dicsys.ai", "Asunto", "<p>Hola <b>mundo</b></p>")

    smtp = smtp_falso.instancias[0]
    assert (smtp.host, smtp.port) == ("smtp.gmail.com", 587)
    assert smtp.pasos == ["starttls", "auth:PLAIN:envio@dicsys.ai"]
    assert smtp.enviado["From"] == "envio@dicsys.ai"
    assert smtp.enviado["To"] == "destino@dicsys.ai"
    assert smtp.enviado["Subject"] == "Asunto"
    assert smtp.enviado.get_body(("plain",)).get_content().strip() == "Hola mundo"
    assert "<b>mundo</b>" in smtp.enviado.get_body(("html",)).get_content()
    assert resultado["status_code"] == 250 and resultado["message_id"]


def test_varios_destinatarios_y_reply_to(smtp_falso):
    _servicio().send(["a@dicsys.ai", "b@dicsys.ai"], "Asunto", "<p>x</p>", from_email="otro@dicsys.ai", reply_to="r@dicsys.ai")

    enviado = smtp_falso.instancias[0].enviado
    assert enviado["To"] == "a@dicsys.ai, b@dicsys.ai"
    assert enviado["From"] == "otro@dicsys.ai" and enviado["Reply-To"] == "r@dicsys.ai"


def test_rechazo_de_autenticacion_da_500_con_el_motivo(smtp_falso):
    smtp_falso.error_al_autenticar = smtplib.SMTPAuthenticationError(534, b"5.7.9 Application-specific password required")

    with pytest.raises(HTTPException) as error:
        _servicio().send("destino@dicsys.ai", "Asunto", "<p>x</p>")

    assert error.value.status_code == 500
    assert "Application-specific password required" in error.value.detail


def test_sin_credenciales_da_500_sin_abrir_conexion(smtp_falso):
    with pytest.raises(HTTPException) as error:
        EmailService().send("destino@dicsys.ai", "Asunto", "<p>x</p>")

    assert error.value.status_code == 500 and "no está configurado" in error.value.detail
    assert smtp_falso.instancias == []
