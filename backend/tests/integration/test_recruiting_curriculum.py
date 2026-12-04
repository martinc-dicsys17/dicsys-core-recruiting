"""Currícula en PDF de un candidato (GET /api/v1/recruiting/candidatos/{id}/curriculum): acceso igual al de la ficha,
descarga directa con el nombre del candidato, contenido real de la ficha y del CV adjunto (sin datos internos ni de
otros candidatos, sin repetir tecnologías), información incompleta, CV ilegible, mucho contenido (varias páginas) y
error de generación."""

import unicodedata
import uuid
from datetime import date
from urllib.parse import quote

import pymupdf
import pytest

from backend.modules.recruiting import curriculum_services
from backend.modules.recruiting.curriculum_services import CurriculumService
from backend.modules.recruiting.models import Candidato, Ciudad, Provincia, RecruitingSkill
from backend.tests.helpers.auth import auth_headers

pytestmark = pytest.mark.integration

URL = "/api/v1/recruiting/candidatos"
PERMISOS = ["recruiting", "recruiting.candidatos"]


@pytest.fixture
def empresa(data_factory):
    return data_factory.empresa()


@pytest.fixture
def usuario_con_grupo(data_factory, empresa):
    def crear(nombre_grupo="Recruiting", permisos=PERMISOS):
        usuario = data_factory.usuario()
        grupo = data_factory.grupo(nombre=f"{nombre_grupo} {uuid.uuid4().hex[:6]}")
        data_factory.asignar_empresa(usuario, empresa)
        data_factory.asignar_grupo(usuario, grupo, empresa)
        data_factory.permisos(grupo, permisos)
        return usuario

    return crear


@pytest.fixture
def reclutador(usuario_con_grupo):
    return usuario_con_grupo()


@pytest.fixture
def candidato(db_session):
    def crear(empresa, **campos):
        base = dict(
            empresa_id=empresa.id,
            nombre="Franco",
            apellido="Castro",
            email=f"{uuid.uuid4().hex}@example.com",
            estado="Activo",
        )
        guardado = Candidato(**{**base, **campos})
        db_session.add(guardado)
        db_session.flush()
        return guardado

    return crear


@pytest.fixture
def completo(db_session, empresa, candidato):
    """Un candidato con datos reales y con los datos internos que la currícula no debe mostrar."""
    provincia = Provincia(nombre="Cordoba")
    db_session.add(provincia)
    db_session.flush()
    ciudad = Ciudad(nombre="Rio Cuarto", provincia_id=provincia.provincia_id)
    db_session.add(ciudad)
    db_session.add_all(
        [
            RecruitingSkill(nombre="Python", categoria="Lenguajes de Programacion"),
            RecruitingSkill(nombre="PostgreSQL", categoria="Base de Datos"),
        ]
    )
    db_session.flush()
    return candidato(
        empresa,
        nombre="Franco",
        apellido="Castro",
        email="franco.castro@ejemplo.com",
        telefono="+54 9 351 7654321",
        provincia_id=provincia.provincia_id,
        ciudad_id=ciudad.ciudad_id,
        linkedin_url="https://www.linkedin.com/in/franco-castro",
        headline="Lider Tecnico Backend",
        seniority="Senior",
        modalidad="Remoto",
        skills=["Python", "PostgreSQL", "Docker"],
        habilidades=["Liderazgo", "Comunicacion"],
        # Internos: nada de esto va a la currícula
        dni="30123456",
        fecha_nacimiento=date(1984, 3, 17),
        pretension_salarial=1850000,
        fuente="Referido interno",
        observaciones="Nota interna del reclutador",
        codigo="C-9876",
        is_blacklist=True,
    )


def curricula(client, usuario, empresa, candidato) -> str:
    """El texto de la currícula del candidato, pedida por el usuario."""
    return texto_del_pdf(client.get(f"{URL}/{candidato.id}/curriculum", headers=auth_headers(usuario, empresa)).content)


def texto_del_pdf(contenido: bytes) -> str:
    documento = pymupdf.open("pdf", contenido)
    try:
        # Renglones unidos (en la columna lateral un texto largo se parte) y ligaduras tipográficas («ﬁ») como letras
        texto = " ".join(" ".join(pagina.get_text() for pagina in documento).split())
        return unicodedata.normalize("NFKC", texto)
    finally:
        documento.close()


def paginas_del_pdf(contenido: bytes) -> int:
    documento = pymupdf.open("pdf", contenido)
    try:
        return len(documento)
    finally:
        documento.close()


# --- Descarga y contenido -------------------------------------------------------------------------------------------


def test_descarga_el_pdf_con_el_nombre_del_candidato(client, reclutador, empresa, completo):
    respuesta = client.get(f"{URL}/{completo.id}/curriculum", headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"] == "application/pdf"
    disposicion = respuesta.headers["content-disposition"]
    assert disposicion.startswith("attachment;")
    assert 'filename="curricular_Franco_Castro.pdf"' in disposicion
    assert respuesta.content.startswith(b"%PDF")
    assert int(respuesta.headers["content-length"]) == len(respuesta.content)


def test_el_pdf_lleva_los_datos_reales_de_la_ficha(client, reclutador, empresa, completo):
    texto = curricula(client, reclutador, empresa, completo)
    for esperado in (
        "FRANCO CASTRO",
        "CURRICULUM",
        "franco.castro@ejemplo.com",
        "+54 9 351 7654321",
        "Rio Cuarto, Cordoba",
        "linkedin.com/in/franco-castro",
        "PERFIL TÉCNICO",
        "Lider Tecnico Backend",
        "Seniority: Senior",
        "CONOCIMIENTOS",
        "TÉCNICOS",
        "Lenguajes de Programacion",
        "Python",
        "Base de Datos",
        "PostgreSQL",
        "Otras tecnologías",
        "Docker",
        "HABILIDADES",
        "Liderazgo",
        "Comunicacion",
    ):
        assert esperado in texto, esperado


def test_el_pdf_no_filtra_datos_internos(client, reclutador, empresa, completo):
    texto = curricula(client, reclutador, empresa, completo)
    for prohibido in (
        "30123456",
        "1984",
        "17/03",
        "1850000",
        "1.850.000",
        "Referido interno",
        "Nota interna del reclutador",
        "C-9876",
        "Blacklist",
        str(completo.id),
        "Remoto",
    ):
        assert prohibido not in texto, prohibido


def test_no_mezcla_datos_de_otros_candidatos(client, reclutador, empresa, completo, candidato):
    otro = candidato(empresa, nombre="Beatriz", apellido="Gomez", email="beatriz@ejemplo.com", skills=["Kotlin"])
    texto = curricula(client, reclutador, empresa, completo)
    assert "FRANCO CASTRO" in texto
    for ajeno in ("Beatriz", "Gomez", "beatriz@ejemplo.com", "Kotlin"):
        assert ajeno not in texto
    assert otro.id != completo.id


def test_con_poca_informacion_omite_las_secciones_vacias(client, reclutador, empresa, candidato):
    guardado = candidato(empresa, nombre="Ana", apellido="Lopez", email="ana@ejemplo.com", skills=[], habilidades=None)
    respuesta = client.get(f"{URL}/{guardado.id}/curriculum", headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 200
    texto = texto_del_pdf(respuesta.content)
    assert "ANA LOPEZ" in texto and "ana@ejemplo.com" in texto
    for omitida in ("CONOCIMIENTOS", "HABILIDADES", "PERFIL", "EXPERIENCIA", "FORMACIÓN", "IDIOMAS", "Teléfono",
                    "LinkedIn", "Sin información"):
        assert omitida not in texto, omitida
    assert paginas_del_pdf(respuesta.content) == 1


def test_sin_provincia_ni_ciudad_usa_la_ubicacion_de_texto(client, reclutador, empresa, candidato):
    guardado = candidato(empresa, ubicacion="Mendoza, Mendoza")
    texto = curricula(client, reclutador, empresa, guardado)
    assert "Mendoza, Mendoza" in texto


def test_el_texto_con_html_se_dibuja_literal(client, reclutador, empresa, candidato):
    guardado = candidato(empresa, headline="Dev <b>Senior</b> & Lider", skills=["C++", "<script>x</script>"])
    texto = curricula(client, reclutador, empresa, guardado)
    assert "Dev <b>Senior</b> & Lider" in texto
    assert "<script>x</script>" in texto


def test_nombre_largo_y_mucho_contenido_generan_varias_paginas_validas(client, reclutador, empresa, candidato):
    guardado = candidato(
        empresa,
        nombre="Maria de los Angeles",
        apellido="Fernandez de Kirchner Rodriguez Zapata",
        skills=[f"Tecnologia {i}" for i in range(120)],
        habilidades=[f"Habilidad {i}" for i in range(40)],
        headline="Desarrolladora Full Stack",
    )
    respuesta = client.get(f"{URL}/{guardado.id}/curriculum", headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 200
    assert paginas_del_pdf(respuesta.content) >= 2
    texto = texto_del_pdf(respuesta.content)
    assert "Tecnologia 119" in texto and "Habilidad 39" in texto


def test_las_tecnologias_repetidas_se_muestran_una_vez(client, reclutador, empresa, candidato):
    guardado = candidato(empresa, skills=["Python", "python", " Python ", "Go"])
    texto = curricula(client, reclutador, empresa, guardado)
    assert texto.lower().count("python") == 1


def test_los_valores_de_relleno_de_la_ficha_no_se_muestran(client, reclutador, empresa, candidato, db_session):
    provincia = Provincia(nombre="No identificada")
    db_session.add(provincia)
    db_session.flush()
    guardado = candidato(
        empresa, ubicacion="Otros", provincia_id=provincia.provincia_id, linkedin_url="N/A", headline="Otro"
    )
    texto = curricula(client, reclutador, empresa, guardado)
    for relleno in ("Otros", "No identificada", "Ubicación", "LinkedIn", "Otro", "PERFIL"):
        assert relleno not in texto, relleno


# --- CV adjunto -----------------------------------------------------------------------------------------------------

TEXTO_CV = [
    "LUCIA RAMOS",
    "ESPECIALISTA BI",
    "ACERCA DE MÍ",
    "Analista de datos orientada a la calidad de la información.",
    "lucia.ramos@ejemplo.com",
    "DNI: 28.765.432",
    "Fecha de nacimiento: 05/09/1988",
    "EXPERIENCIA PROFESIONAL",
    "Empresa DatosSur - feb 2021",
    "• Diseño y desarrollo de ETLs para el área comercial.",
    "• Mantenimiento de procedimientos almacenados.",
    "Analista Junior | Consultora Andina S.A.",
    "03/2018 - 01/2021",
    "• Reportes mensuales de ventas.",
    "EDUCACIÓN",
    "Universidad del Centro",
    "Licenciatura en Sistemas",
    "2012 - 2017",
    "CURSOS",
    "Certificado en Modelado de Datos",
    "IDIOMAS",
    "Inglés (B2)",
    "PRETENSIÓN SALARIAL: 2.300.000",
    "HABILIDADES",
    "• SQL Server Integration Services (SSIS)",
    "• Microsoft Power BI",
    "• Looker Studio",
    "• Trabajo en equipo",
]


def pdf_de_texto(renglones) -> bytes:
    """Un CV en PDF digital (con texto seleccionable), como los que suben los candidatos."""
    documento = pymupdf.open()
    pagina = documento.new_page()
    for k, renglon in enumerate(renglones):
        pagina.insert_text((50, 60 + k * 16), renglon, fontsize=10)
    contenido = documento.tobytes()
    documento.close()
    return contenido


@pytest.fixture
def con_cv(db_session, empresa, candidato, fake_storage):
    db_session.add_all(
        [
            RecruitingSkill(nombre="SSIS", categoria="Data & Analytics", sinonimos=["sql server integration services"]),
            RecruitingSkill(
                nombre="Power BI", categoria="Data & Analytics", sinonimos=["power bi", "microsoft power bi"]
            ),
        ]
    )
    db_session.flush()
    guardado = candidato(empresa, nombre="Lucia", apellido="Ramos", skills=["SSIS", "Power BI"], habilidades=[])
    guardado.cv_url = f"recruiting/cv/{guardado.id}.pdf"
    db_session.flush()
    fake_storage.upload(guardado.cv_url, pdf_de_texto(TEXTO_CV), "application/pdf")
    return guardado


def test_con_cv_adjunto_usa_la_experiencia_formacion_cursos_e_idiomas_del_cv(client, reclutador, empresa, con_cv):
    respuesta = client.get(f"{URL}/{con_cv.id}/curriculum", headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 200
    texto = texto_del_pdf(respuesta.content)
    for esperado in (
        "PERFIL TÉCNICO",
        "Especialista BI",
        "Analista de datos orientada a la calidad de la información.",
        "EXPERIENCIA LABORAL",
        "DATOSSUR",
        "Feb 2021",
        "Diseño y desarrollo de ETLs para el área comercial.",
        "CONSULTORA ANDINA S.A.",
        "Analista Junior",
        "03/2018 - 01/2021",
        "Reportes mensuales de ventas.",
        "FORMACIÓN PROFESIONAL",
        "Universidad del Centro",
        "Licenciatura en Sistemas",
        "2012 - 2017",
        "Certificado en Modelado de Datos",
        "IDIOMAS",
        "Inglés (B2)",
        "Looker Studio",
        "Trabajo en equipo",
    ):
        assert esperado in texto, esperado
    # La experiencia más reciente va primero
    assert texto.index("DATOSSUR") < texto.index("CONSULTORA ANDINA S.A.")


def test_con_cv_adjunto_no_pasan_datos_sensibles_del_cv(client, reclutador, empresa, con_cv):
    texto = curricula(client, reclutador, empresa, con_cv)
    for prohibido in ("28.765.432", "05/09/1988", "nacimiento", "DNI", "2.300.000", "PRETENSIÓN"):
        assert prohibido not in texto, prohibido


def test_las_tecnologias_del_cv_que_ya_estan_en_la_ficha_no_se_repiten(client, reclutador, empresa, con_cv):
    texto = curricula(client, reclutador, empresa, con_cv)
    assert "SQL Server Integration Services" not in texto  # sinónimo de SSIS, que ya está en la ficha
    assert "Microsoft Power BI" not in texto
    assert texto.count("Power BI") == 1 and texto.count("SSIS") == 1


def test_si_el_cv_no_se_puede_leer_sale_con_los_datos_de_la_ficha(client, reclutador, empresa, con_cv, fake_storage):
    fake_storage.files.clear()  # el archivo ya no está en el storage
    respuesta = client.get(f"{URL}/{con_cv.id}/curriculum", headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 200
    texto = texto_del_pdf(respuesta.content)
    assert "LUCIA RAMOS" in texto and "SSIS" in texto
    assert "EXPERIENCIA" not in texto


def test_si_el_analisis_del_cv_falla_sale_con_los_datos_de_la_ficha(client, reclutador, empresa, con_cv, monkeypatch):
    def romper(*_args):
        raise ValueError("forma de CV no contemplada")

    monkeypatch.setattr(curriculum_services, "analizar_cv", romper)
    respuesta = client.get(f"{URL}/{con_cv.id}/curriculum", headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 200
    assert "LUCIA RAMOS" in texto_del_pdf(respuesta.content)


def test_el_cv_de_un_candidato_no_aparece_en_la_curricula_de_otro(client, reclutador, empresa, con_cv, candidato):
    otro = candidato(empresa, nombre="Beatriz", apellido="Gomez")
    texto = curricula(client, reclutador, empresa, otro)
    for ajeno in ("DATOSSUR", "Especialista BI", "Universidad del Centro", "Inglés"):
        assert ajeno not in texto, ajeno


# --- Nombre del archivo ---------------------------------------------------------------------------------------------


def test_el_nombre_del_archivo_conserva_tildes_en_filename_extendido(client, reclutador, empresa, candidato):
    guardado = candidato(empresa, nombre="Jose Maria", apellido="Muñoz")
    respuesta = client.get(f"{URL}/{guardado.id}/curriculum", headers=auth_headers(reclutador, empresa))
    disposicion = respuesta.headers["content-disposition"]
    assert 'filename="curricular_Jose_Maria_Munoz.pdf"' in disposicion
    assert f"filename*=UTF-8''{quote('curricular_Jose_Maria_Muñoz.pdf')}" in disposicion


def test_nombre_archivo_quita_los_caracteres_no_admitidos():
    candidato = Candidato(nombre='Ana/Maria', apellido='Lo:pez "X"?')
    assert CurriculumService.nombre_archivo(candidato) == "curricular_AnaMaria_Lopez_X.pdf"
    assert CurriculumService.nombre_archivo(Candidato(nombre="", apellido="")) == "curricular_Candidato.pdf"
    assert CurriculumService.nombre_archivo(Candidato(nombre="Franco  Martin", apellido="Castro")) == "curricular_Franco_Martin_Castro.pdf"


# --- Acceso ---------------------------------------------------------------------------------------------------------


def test_sin_token_responde_401(client, completo):
    assert client.get(f"{URL}/{completo.id}/curriculum").status_code == 401


def test_sin_el_item_candidatos_responde_403(client, usuario_con_grupo, empresa, completo):
    usuario = usuario_con_grupo(permisos=["recruiting", "recruiting.dashboard"])
    assert client.get(f"{URL}/{completo.id}/curriculum", headers=auth_headers(usuario, empresa)).status_code == 403


def test_un_candidato_de_otra_empresa_o_inexistente_responde_404(client, reclutador, empresa, data_factory, candidato):
    ajeno = candidato(data_factory.empresa(), nombre="Ajeno")
    cabeceras = auth_headers(reclutador, empresa)
    assert client.get(f"{URL}/{ajeno.id}/curriculum", headers=cabeceras).status_code == 404
    assert client.get(f"{URL}/{uuid.uuid4()}/curriculum", headers=cabeceras).status_code == 404


def test_un_candidato_dado_de_baja_responde_404(client, reclutador, empresa, candidato):
    from datetime import datetime

    baja = candidato(empresa, deleted_at=datetime(2026, 1, 1), activo=False)
    assert client.get(f"{URL}/{baja.id}/curriculum", headers=auth_headers(reclutador, empresa)).status_code == 404


def test_un_id_mal_formado_responde_422(client, reclutador, empresa):
    assert client.get(f"{URL}/no-es-un-uuid/curriculum", headers=auth_headers(reclutador, empresa)).status_code == 422


def test_un_candidato_que_cargo_otro_usuario_responde_403_como_la_ficha(client, usuario_con_grupo, empresa, candidato):
    dueno = usuario_con_grupo("Comercial")
    otro = usuario_con_grupo("Comercial")
    guardado = candidato(empresa, creador_id=dueno.id)
    assert client.get(f"{URL}/{guardado.id}/curriculum", headers=auth_headers(dueno, empresa)).status_code == 200
    assert client.get(f"{URL}/{guardado.id}/curriculum", headers=auth_headers(otro, empresa)).status_code == 403


# --- Error de generación --------------------------------------------------------------------------------------------


def test_si_falla_el_dibujo_responde_500_con_mensaje_y_sin_detalles(client, reclutador, empresa, completo, monkeypatch):
    def romper(_datos):
        raise RuntimeError("detalle interno que no debe salir")

    monkeypatch.setattr(curriculum_services, "generar_pdf", romper)
    respuesta = client.get(f"{URL}/{completo.id}/curriculum", headers=auth_headers(reclutador, empresa))
    assert respuesta.status_code == 500
    assert respuesta.json() == {"detail": curriculum_services.MENSAJE_ERROR_CURRICULUM}
    assert "detalle interno" not in respuesta.text
