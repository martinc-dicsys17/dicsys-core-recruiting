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


def asunto_entrevista_lider(candidato: str, busqueda: str) -> str:
    """Una sola línea: un salto en el nombre o el título haría que el SMTP rechace el encabezado."""
    return " ".join(f"Dicsys | Candidato para tu entrevista: {candidato} – {busqueda}".split())


def pretension_ars(importe: int) -> str:
    """Importe entero con puntos de miles: `$ 1.234.567 ARS`."""
    return f"$ {importe:,}".replace(",", ".") + " ARS"


def entrevista_lider(
    *,
    lider: str,
    nombre: str,
    apellido: str,
    email: Optional[str],
    telefono: Optional[str],
    busqueda: str,
    cliente: Optional[str],
    etapa_anterior: Optional[str],
    etapa_nueva: str,
    fecha_hora: str,
    movido_por: Optional[str],
    pretension: Optional[int],
    feedback: Optional[str],
) -> str:
    """Aviso al líder de que un candidato pasó a su Entrevista Líder Dicsys. Todo dato pasa por `e()`."""
    sin_dato = "No informado"
    filas = [
        ("👤", "Candidato", correo.e(f"{nombre} {apellido}")),
        ("✉️", "Email", correo.e(email or sin_dato)),
        ("📞", "Teléfono", correo.e(telefono or sin_dato)),
        ("💼", "Búsqueda", correo.e(busqueda)),
        ("🏢", "Cliente", correo.e(cliente or sin_dato)),
        ("🔄", "Cambio de etapa", f"{correo.e(etapa_anterior or 'Sin etapa previa')} → {correo.e(etapa_nueva)}"),
        ("🕒", "Fecha y hora", correo.e(fecha_hora)),
        ("🧑‍💼", "Movido por", correo.e(movido_por or sin_dato)),
        ("💰", "Pretensión salarial bruta", correo.e(pretension_ars(pretension)) if pretension else sin_dato),
    ]
    feedback_html = (
        correo.caja(f"<strong>Feedback de la etapa:</strong><br>{correo.e(feedback)}", icono="📝") if feedback else ""
    )
    return correo.pagina(
        titulo="Candidato para tu entrevista",
        icono="🤝",
        nombre_marca="Dicsys",
        cuerpo=(
            correo.parrafo(f"Estimado/a <strong>{correo.e(lider)}</strong>,")
            + correo.parrafo(
                "Te informamos que un candidato avanzó a la etapa de <strong>Entrevista Líder Dicsys</strong> y "
                "queda a la espera de tu entrevista. Estos son los datos:"
            )
            + correo.credenciales(filas)
            + feedback_html
            + correo.parrafo("Saludos cordiales,<br><strong>Equipo de Talento – Dicsys</strong>")
        ),
    )
