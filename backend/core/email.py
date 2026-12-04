"""
Módulo de envío de correos electrónicos por SMTP (Google Workspace: smtp.gmail.com, puerto 587, STARTTLS).
"""

import logging
import re
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import List, Optional, Union

from fastapi import HTTPException
from pydantic import BaseModel

from backend.core.adapter_proxy import AdapterProxy
from backend.core.config import settings

logger = logging.getLogger(__name__)

TIMEOUT_SMTP_SEGUNDOS = 20


class EmailSchema(BaseModel):
    """Esquema para envío de correos."""

    to: Union[str, List[str]]
    subject: str
    html: str
    from_email: Optional[str] = None
    reply_to: Optional[str] = None


def _texto_plano(html: str) -> str:
    """Versión de texto del HTML: los mails con las dos partes (texto y HTML) caen menos en spam."""
    sin_estilos = re.sub(r"(?is)<(style|script).*?</\1>", "", html)
    con_saltos = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|h[1-6]|li)>", "\n", sin_estilos)
    texto = re.sub(r"<[^>]+>", "", con_saltos)
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


class EmailService:
    """Servicio para envío de correos electrónicos por SMTP con STARTTLS."""

    def __init__(self):
        self._host: Optional[str] = None
        self._port: int = 587
        self._user: Optional[str] = None
        self._password: Optional[str] = None
        self._default_from: str = "noreply@example.com"

    def configure(
        self, host: str, port: int, user: str, password: str, default_from: Optional[str] = None
    ):
        """
        Configura el servicio de email.

        Args:
            host: Servidor SMTP (smtp.gmail.com)
            port: Puerto SMTP con STARTTLS (587)
            user: Usuario de la cuenta que autentica
            password: Contraseña (con 2FA, una contraseña de aplicación)
            default_from: Email remitente por defecto
        """
        self._host, self._port, self._user, self._password = host, port, user, password
        if default_from:
            self._default_from = default_from

    def _ensure_configured(self):
        """Verifica que el servicio esté configurado."""
        if not (self._host and self._user and self._password):
            logger.error("❌ Email service no configurado - falta SMTP_USER o SMTP_PASSWORD")
            raise HTTPException(status_code=500, detail="El servicio de email no está configurado")

    def send(
        self,
        to: Union[str, List[str]],
        subject: str,
        html: str,
        from_email: Optional[str] = None,
        reply_to: Optional[str] = None,
    ) -> dict:
        """
        Envía un correo electrónico.

        Args:
            to: Destinatario(s) del correo
            subject: Asunto del correo
            html: Contenido HTML del correo
            from_email: Email remitente (opcional, usa default si no se especifica)
            reply_to: Email para respuestas (opcional)

        Returns:
            dict: status_code (250 si el servidor SMTP lo aceptó) y message_id

        Raises:
            HTTPException: Si hay error en el envío
        """
        self._ensure_configured()

        try:
            sender = from_email or self._default_from
            recipients = to if isinstance(to, list) else [to]

            logger.info(f"📧 Enviando email a: {recipients}, subject: {subject}")
            logger.debug(f"📧 From: {sender} (SMTP {self._host}:{self._port} como {self._user})")

            message = EmailMessage()
            message["From"] = sender
            message["To"] = ", ".join(recipients)
            message["Subject"] = subject
            message["Date"] = formatdate(localtime=True)
            message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1])
            if reply_to:
                message["Reply-To"] = reply_to
            message.set_content(_texto_plano(html) or subject)
            message.add_alternative(html, subtype="html")

            with smtplib.SMTP(self._host, self._port, timeout=TIMEOUT_SMTP_SEGUNDOS) as smtp:
                smtp.starttls()
                # PLAIN directo (sobre TLS) y no login(): si el servidor rechaza, login() prueba otro mecanismo y Gmail
                # corta la conexión, con lo que el motivo real del rechazo (por ejemplo 534) se pierde.
                smtp.user, smtp.password = self._user, self._password
                smtp.auth("PLAIN", smtp.auth_plain, initial_response_ok=True)
                rechazados = smtp.send_message(message)

            if rechazados:
                raise RuntimeError(f"El servidor SMTP rechazó a: {list(rechazados)}")

            logger.info(f"✅ Email enviado exitosamente por SMTP a {recipients}")
            return {"status_code": 250, "message_id": message["Message-ID"]}

        except Exception as e:
            logger.error(f"❌ Error enviando email: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Error al enviar correo: {str(e)}")

    def send_from_schema(self, email: EmailSchema) -> dict:
        """
        Envía un correo usando un esquema EmailSchema.

        Args:
            email: Esquema con los datos del correo

        Returns:
            dict: status_code y message_id
        """
        return self.send(
            to=email.to, subject=email.subject, html=email.html, from_email=email.from_email, reply_to=email.reply_to
        )


# Fachada estable: los callers conservan la referencia y tests cambian el adaptador.
email_service = AdapterProxy(EmailService())


def init_email_service():
    """
    Inicializa el servicio de email con la configuración de la aplicación.
    Llamar esta función al iniciar la aplicación.
    """
    if settings.smtp_user and settings.smtp_password:
        email_service.configure(
            settings.smtp_host, settings.smtp_port, settings.smtp_user, settings.smtp_password, settings.email_from
        )
        logger.info(
            f"✅ Email service configurado por SMTP ({settings.smtp_host}:{settings.smtp_port}). From: {settings.email_from}"
        )
    else:
        logger.warning("⚠️ SMTP_USER o SMTP_PASSWORD no configurados - emails deshabilitados")
