"""Analizador del texto de un CV para la currícula (`curriculum_cv.analizar_cv`).

Textos ficticios con las formas reales que se ven en los CV (OCR, columnas, fechas en varios formatos, encabezados en
mayúsculas o espaciados). Lo que importa: separar bien cada sección, no inventar datos y no dejar pasar datos
sensibles (DNI, nacimiento, pretensión salarial, domicilio).
"""

from backend.modules.recruiting.curriculum_cv import analizar_cv

CV_OCR = """LUCIA RAMOS
ESPECIALISTA BI
ACERCA DE MÍ
Estudiante de la Tecnicatura en Sistemas.
lucia.ramos@example.com
2475-000000
Ciudad de Pergamino
DNI: 30.123.456
Fecha de nacimiento: 17/03/1990
EDUCACIÓN
Universidad del Centro
Me considero una persona proactiva y responsable.
EXPERIENCIA PROFESIONAL
Empresa DatosSur - feb 2021
• Diseño y desarrollo de ETLs para optimizar el flujo de datos, garantizando una
gestión eficaz de la información.
• Creación y mantenimiento de procedimientos almacenados (Stored Procedures)
para automatizar operaciones del sistema.
• Desarrollo de tableros con Power BI.
HABILIDADES
• SQL Server Integration Services (SSIS)
• Microsoft Power BI
• Trabajo en equipo
"""


def test_cv_con_ocr_separa_titulo_resumen_experiencia_y_formacion():
    cv = analizar_cv(CV_OCR, "Lucia Ramos")
    assert cv.titulo == "Especialista BI"
    assert cv.resumen == [
        "Estudiante de la Tecnicatura en Sistemas.",
        "Me considero una persona proactiva y responsable.",
    ]
    assert len(cv.experiencias) == 1
    exp = cv.experiencias[0]
    assert exp.empresa == "DatosSur"
    assert exp.puesto is None  # el CV no lo dice: no se inventa
    assert exp.periodo == "Feb 2021"
    assert exp.tareas == [
        "Diseño y desarrollo de ETLs para optimizar el flujo de datos, garantizando una gestión eficaz de la "
        "información.",
        "Creación y mantenimiento de procedimientos almacenados (Stored Procedures) para automatizar operaciones del "
        "sistema.",
        "Desarrollo de tableros con Power BI.",
    ]
    assert [f.institucion for f in cv.formacion] == ["Universidad del Centro"]
    assert cv.habilidades_sin_aclarar == [
        "SQL Server Integration Services (SSIS)",
        "Microsoft Power BI",
        "Trabajo en equipo",
    ]


def test_no_pasan_datos_sensibles_ni_de_contacto():
    cv = analizar_cv(CV_OCR, "Lucia Ramos")
    todo = repr(cv)
    for prohibido in ("30.123.456", "17/03/1990", "nacimiento", "DNI", "lucia.ramos@example.com", "2475-000000",
                      "Pergamino", "LUCIA RAMOS"):
        assert prohibido not in todo, prohibido


CV_COMPLETO = """Martina Gil
Desarrolladora Backend
PERFIL
Desarrolladora con experiencia en APIs y datos.
EXPERIENCIA LABORAL
Data Engineer at Nubeteca
Marzo 2023 - Actualidad
• Pipelines de datos en la nube.
Backend Developer | Comercios Unidos S.A.
01/2020 - 02/2023
- Desarrollo de APIs REST.
- Mantenimiento de servicios.
01/07/2018 - 31/12/2019
Comisión Provincial de
Investigaciones (CPI).
Analista Programadora
• Sistemas internos.
FORMACIÓN ACADÉMICA
Universidad Nacional del Sur
Ingeniería en Sistemas
2014 - 2019
CURSOS Y CERTIFICACIONES
Certificado en Oracle SQL
2021
INSTITUTO DE DATOS
Lima, Perú
Scrum Foundation Professional Certificate.
IDIOMAS
Inglés (B2)
Portugués - Básico
PRETENSIÓN SALARIAL: 1.500.000
CONOCIMIENTOS TÉCNICOS
Lenguajes: Python, Java, Go
Bases de datos: PostgreSQL, MongoDB
"""


def test_cv_completo_ordena_y_separa_las_experiencias():
    cv = analizar_cv(CV_COMPLETO, "Martina Gil")
    assert cv.titulo == "Desarrolladora Backend"
    assert [(e.empresa, e.puesto, e.periodo) for e in cv.experiencias] == [
        ("Nubeteca", "Data Engineer", "Marzo 2023 - Actualidad"),
        ("Comercios Unidos S.A.", "Backend Developer", "01/2020 - 02/2023"),
        ("Comisión Provincial de Investigaciones (CPI).", "Analista Programadora", "01/07/2018 - 31/12/2019"),
    ]
    assert cv.experiencias[1].tareas == ["Desarrollo de APIs REST.", "Mantenimiento de servicios."]
    assert cv.experiencias[2].tareas == ["Sistemas internos."]


def test_cv_completo_formacion_cursos_idiomas_y_tecnologias():
    cv = analizar_cv(CV_COMPLETO, "Martina Gil")
    assert len(cv.formacion) == 1
    edu = cv.formacion[0]
    assert edu.institucion == "Universidad Nacional del Sur"
    assert "Ingeniería en Sistemas" in edu.detalle
    assert edu.periodo == "2014 - 2019"
    assert cv.complementaria == [
        "Certificado en Oracle SQL – 2021 – INSTITUTO DE DATOS",
        "Scrum Foundation Professional Certificate.",
    ]
    assert cv.idiomas == ["Inglés (B2)", "Portugués - Básico"]
    assert ("Lenguajes", "Python") in cv.tecnologias
    assert ("Bases de datos", "MongoDB") in cv.tecnologias
    assert "1.500.000" not in repr(cv)


def test_sin_fechas_no_inventa_encabezados():
    texto = "EXPERIENCIA\nTrabajé en soporte técnico y administración de redes.\nAtención a usuarios internos.\n"
    cv = analizar_cv(texto, "")
    assert len(cv.experiencias) == 1
    assert cv.experiencias[0].empresa is None and cv.experiencias[0].puesto is None
    assert cv.experiencias[0].periodo is None


def test_proyectos_no_se_presentan_como_experiencia():
    texto = "PROYECTOS Y TRABAJOS\nAnalista de Datos\nTrabajo Final\n2025\n• Tablero de ventas.\n"
    cv = analizar_cv(texto, "")
    assert cv.experiencias == []
    assert len(cv.proyectos) == 1 and cv.proyectos[0].tareas == ["Tablero de ventas."]


def test_texto_vacio_da_resultado_vacio():
    cv = analizar_cv("", "Nadie")
    assert not (cv.titulo or cv.resumen or cv.experiencias or cv.formacion or cv.complementaria or cv.idiomas)


def test_tildes_sueltas_de_latex_se_recomponen():
    cv = analizar_cv("PERFIL\nIngeniera con 5 a˜nos de experiencia en Mart´ınez Datos.\n", "")
    assert cv.resumen == ["Ingeniera con 5 años de experiencia en Martínez Datos."]


def test_la_razon_social_es_la_empresa_aunque_vaya_segunda():
    texto = "EXPERIENCIA\nContadora Senior | Grupo Litoral S.A.\n2019 - Actualidad\n- Cierre de balances.\n"
    exp = analizar_cv(texto, "").experiencias[0]
    assert (exp.empresa, exp.puesto) == ("Grupo Litoral S.A.", "Contadora Senior")


def test_cv_en_ingles():
    texto = (
        "SUMMARY\nSoftware engineer focused on backend services.\nWORK EXPERIENCE\nBackend Engineer at Nubeteca\n"
        "January 2021 - Present\n- Design of REST APIs.\nEDUCATION\nUniversidad Tecnologica Nacional\n"
        "Systems Engineering\n2014 - 2020\nLANGUAGES\nEnglish (C1)\n"
    )
    cv = analizar_cv(texto, "")
    assert cv.resumen == ["Software engineer focused on backend services."]
    assert [(e.empresa, e.puesto, e.periodo) for e in cv.experiencias] == [
        ("Nubeteca", "Backend Engineer", "January 2021 - Present")
    ]
    assert cv.formacion[0].institucion == "Universidad Tecnologica Nacional"
    assert cv.idiomas == ["English (C1)"]


def test_compania_al_comienzo_del_nombre_de_la_empresa_no_es_un_rotulo():
    def encabezado(renglon):
        e = analizar_cv(f"EXPERIENCIA LABORAL\n{renglon}\n2016 - Actualidad\n- Tarea uno.\n", "").experiencias[0]
        return e.empresa, e.puesto

    assert encabezado("Analista de Sistemas | Compania Argentina de Servicios S.A.") == (
        "Compania Argentina de Servicios S.A.",
        "Analista de Sistemas",
    )
    # Con separador sí es un rótulo; «Empresa X» también, como lo escriben algunos CV
    assert encabezado("Compañía: Minera del Sur")[0] == "Minera del Sur"
    assert encabezado("Company: Nubeteca")[0] == "Nubeteca"
    assert encabezado("Empresa QualesGroup")[0] == "QualesGroup"


def test_un_idioma_con_el_nivel_detallado_despues_de_una_coma_no_pierde_el_final():
    texto = (
        "IDIOMAS\nIngles (B2) - Lectura y escritura tecnica avanzada, conversacion intermedia\n"
        "Portugues, Frances\nAleman basico, Datos varios\n"
    )
    assert analizar_cv(texto, "").idiomas == [
        "Ingles (B2) - Lectura y escritura tecnica avanzada, conversacion intermedia",
        "Portugues",  # dos idiomas separados por coma siguen siendo dos
        "Frances",
        "Aleman basico",  # lo que no es un nivel no se pega al idioma
    ]


def test_oficio_y_organizacion_sin_palabras_de_cargo_conocidas():
    texto = "EXPERIENCIA\nRecepcionista | Hotel Central\n2018 - Actualidad\n- Atencion de huespedes.\n"
    exp = analizar_cv(texto, "").experiencias[0]
    assert (exp.empresa, exp.puesto) == ("Hotel Central", "Recepcionista")
