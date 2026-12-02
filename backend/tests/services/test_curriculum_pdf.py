"""Dibujo de la currícula (`curriculum_pdf`), sin base: los datos de contacto largos entran en la columna lateral."""

import pymupdf
import pytest

from backend.modules.recruiting.curriculum_pdf import ANCHO_LATERAL, DatosCurriculum, generar_pdf

LINKEDIN = "linkedin.com/in/maximiliano-fernandez-rodriguez-e2e-123456"


@pytest.mark.parametrize(
    "email",
    [
        "ana@example.com",
        "mariana.quiroga.e2e@example.com",  # se recortaba la última letra
        "maximiliano.fernandez.rodriguez.e2e@example.com",
        "unnombremuylargosinseparadoresdeningunaclaseparaprobarelcorte@dominio.com.ar",
    ],
)
def test_un_email_o_linkedin_largo_entra_completo_en_la_columna_lateral(email):
    datos = DatosCurriculum(nombre_completo="Ana Prueba", email=email, linkedin=LINKEDIN, perfil=["Analista"])
    pdf = generar_pdf(datos)
    pagina = pymupdf.open(stream=pdf, filetype="pdf")[0]
    palabras = [p for p in pagina.get_text("words") if p[0] < ANCHO_LATERAL]
    lateral = "".join(p[4] for p in palabras)
    assert email in lateral
    assert LINKEDIN in lateral
    assert max(p[2] for p in palabras) <= ANCHO_LATERAL - 18  # dentro del área de texto de la columna
