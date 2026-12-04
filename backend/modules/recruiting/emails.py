"""Mails de Recruiting a los candidatos, con el layout de la marca (core/email_layout)."""

from typing import Optional

from backend.core import email_layout as correo

ASUNTO_ENTREVISTA_RRHH = "Dicsys | Avanzaste a la etapa de Entrevista con RRHH"


def entrevista_rrhh(nombre_completo: str, busqueda: str, email_original: Optional[str] = None) -> str:
    """Aviso de que el candidato avanzó a la Entrevista RRHH. Con `email_original` (modo prueba) el mail va a otra
    casilla y arriba dice a quién iba dirigido."""
    aviso_prueba = (
        correo.aclaracion(f"[PRUEBA] Este mail iba dirigido a: {correo.e(email_original)}") if email_original else ""
    )
    return correo.pagina(
        titulo="Avanzaste a la etapa de Entrevista con RRHH",
        icono="✅",
        cuerpo=(
            aviso_prueba
            + correo.parrafo(f"Estimado/a <strong>{correo.e(nombre_completo)}</strong>,")
            + correo.parrafo(
                f"Nos complace informarte que avanzaste a la etapa de entrevista con Recursos Humanos en el proceso de "
                f"selección de la búsqueda <strong>{correo.e(busqueda)}</strong>."
            )
            + correo.parrafo(
                "En los próximos días el equipo se pondrá en contacto con vos para coordinar día y horario."
            )
            + correo.parrafo("Te agradecemos el interés que demostraste en formar parte de nuestro equipo.")
            + correo.parrafo("Saludos cordiales,<br><strong>Equipo de Talento – Dicsys</strong>")
        ),
    )
