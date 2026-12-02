"""Combinación de la ficha y el CV para la currícula (`CurriculumService._conocimientos` y `_perfil`), sin base:
el catálogo de skills se arma en memoria con la misma forma que lee `_Catalogo` de la base."""

from backend.modules.recruiting.curriculum_cv import CvAnalizado
from backend.modules.recruiting.curriculum_services import (
    GRUPO_SIN_CATEGORIA,
    CurriculumService,
    _Catalogo,
    _es_relleno,
)
from backend.modules.recruiting.models import Candidato


def catalogo(skills, habilidades=()):
    """`_Catalogo` sin base: skills = [(nombre, categoria, [sinónimos])]."""
    c = _Catalogo.__new__(_Catalogo)
    c.categoria, c.alias = {}, {}
    for nombre, categoria, sinonimos in skills:
        c.categoria[nombre] = categoria
        for alias in [nombre, *sinonimos]:
            c.alias.setdefault(" ".join(alias.lower().split()), nombre)
    c.habilidades = {h.lower() for h in habilidades}
    return c


CATALOGO = catalogo(
    [
        ("Python", "Desarrollo", ["python"]),
        ("Django", "Desarrollo", ["django"]),
        ("PostgreSQL", "Bases de Datos", ["postgres", "postgresql"]),
        ("Power BI", "Data & Analytics", ["power bi", "microsoft power bi"]),
        ("SSIS", "Data & Analytics", ["sql server integration services"]),
    ],
    habilidades=["trabajo en equipo", "liderazgo"],
)


def cv(**campos) -> CvAnalizado:
    return CvAnalizado(**campos)


def test_las_tecnologias_de_la_ficha_van_por_categoria_y_las_sin_categoria_al_final():
    ficha = ["Django", "Herramienta Propia", "PostgreSQL", "Python"]
    grupos, _ = CurriculumService._conocimientos(CATALOGO, ficha, [], None)
    assert grupos == [
        ("Desarrollo", ["Django", "Python"]),
        ("Bases de Datos", ["PostgreSQL"]),
        (GRUPO_SIN_CATEGORIA, ["Herramienta Propia"]),
    ]


def test_sin_ninguna_categoria_no_hay_rotulo_de_grupo():
    grupos, _ = CurriculumService._conocimientos(CATALOGO, ["Herramienta Propia"], [], None)
    assert grupos == [(None, ["Herramienta Propia"])]


def test_una_tecnologia_del_cv_que_ya_esta_en_la_ficha_no_se_repite():
    analizado = cv(
        tecnologias=[(None, "Postgres"), ("Lenguajes", "python"), (None, "Microsoft Power BI")],
        habilidades_sin_aclarar=["SQL Server Integration Services (SSIS)"],
    )
    grupos, _ = CurriculumService._conocimientos(CATALOGO, ["PostgreSQL", "Python", "Power BI", "SSIS"], [], analizado)
    assert grupos == [
        ("Desarrollo", ["Python"]),
        ("Bases de Datos", ["PostgreSQL"]),
        ("Data & Analytics", ["Power BI", "SSIS"]),
    ]


def test_las_categorias_van_siempre_en_el_mismo_orden():
    con_otras = catalogo(
        [
            ("AWS", "Cloud & DevOps", []),
            ("Airflow", "Data & Analytics", []),
            ("Cypress", "QA & Testing", []),
            ("Jira", "Herramientas & Gestion", []),
            ("MySQL", "Bases de Datos", []),
            ("Java", "Desarrollo", []),
        ]
    )
    # La ficha las guarda en orden alfabético: el orden de los grupos no depende de eso
    ficha = ["AWS", "Airflow", "Cypress", "Herramienta Propia", "Java", "Jira", "MySQL"]
    grupos, _ = CurriculumService._conocimientos(con_otras, ficha, [], None)
    assert [g for g, _ in grupos] == [
        "Desarrollo",
        "Bases de Datos",
        "Data & Analytics",
        "Cloud & DevOps",
        "QA & Testing",
        "Herramientas & Gestion",
        GRUPO_SIN_CATEGORIA,
    ]


def test_lo_del_cv_que_no_esta_en_el_catalogo_va_a_otras_tecnologias_sin_los_rotulos_del_cv():
    analizado = cv(tecnologias=[("Herramientas", "Zentrix Studio"), ("Lenguajes", "Django")])
    grupos, _ = CurriculumService._conocimientos(CATALOGO, ["Python"], [], analizado)
    # Django es del catálogo: va a su categoría; Zentrix no: «Otras tecnologías», nunca «Herramientas»
    assert grupos == [("Desarrollo", ["Python", "Django"]), (GRUPO_SIN_CATEGORIA, ["Zentrix Studio"])]


def test_un_rotulo_escrito_como_item_no_es_una_tecnologia():
    analizado = cv(tecnologias=[(None, "Programming languages"), (None, "Fortran"), (None, "Databases")])
    grupos, _ = CurriculumService._conocimientos(CATALOGO, [], [], analizado)
    assert grupos == [(None, ["Fortran"])]


def test_habilidades_de_la_ficha_y_del_cv_sin_repetir_y_las_tecnicas_a_conocimientos():
    analizado = cv(
        habilidades=["Trabajo en Equipo", "Empatía"],
        habilidades_sin_aclarar=["Liderazgo", "Comunicación efectiva", "Django", "Zentrix Studio"],
    )
    grupos, habilidades = CurriculumService._conocimientos(CATALOGO, [], ["Trabajo en equipo"], analizado)
    assert habilidades == ["Trabajo en equipo", "Empatía", "Liderazgo", "Comunicación efectiva"]
    assert grupos == [("Desarrollo", ["Django"]), (GRUPO_SIN_CATEGORIA, ["Zentrix Studio"])]


def perfil(puesto, titulo_cv, seniority=None):
    return CurriculumService._perfil(Candidato(headline=puesto, seniority=seniority), cv(titulo=titulo_cv))


def test_perfil_el_puesto_de_la_ficha_es_el_titulo_principal():
    # El ejemplo pedido: el título del CV equivalente no se repite
    esperado = ["Desarrollador Backend", "Seniority: Senior"]
    assert perfil("Desarrollador Backend", "Software Engineer", "Senior") == esperado
    # Traducciones y sinónimos (misma familia de rol) no se repiten
    assert perfil("Desarrollador Backend", "Backend Developer") == ["Desarrollador Backend"]
    assert perfil("Data Analyst / BI Analyst", "Analista de Datos") == ["Data Analyst / BI Analyst"]
    assert perfil("Data Analyst / BI Analyst", "Especialista BI") == ["Data Analyst / BI Analyst"]
    assert perfil("Especialista BI Senior", "Especialista BI") == ["Especialista BI Senior"]


def test_perfil_el_titulo_del_cv_se_suma_solo_si_dice_algo_distinto():
    assert perfil("Desarrollador Backend", "Líder Técnico") == ["Desarrollador Backend", "Líder Técnico"]
    assert perfil("Data Architect", "Data Engineer") == ["Data Architect", "Data Engineer"]
    assert perfil("Analista Funcional", "Analista de Procesos") == ["Analista Funcional", "Analista de Procesos"]


def test_perfil_sin_puesto_en_la_ficha_usa_el_titulo_del_cv():
    assert perfil(None, "Especialista BI") == ["Especialista BI"]
    assert perfil("Otro", "Contadora", "Junior") == ["Contadora", "Seniority: Junior"]  # «Otro» es relleno
    # Sin CV: el puesto de la ficha; un valor de relleno no se muestra
    assert CurriculumService._perfil(Candidato(headline="Analista QA"), None) == ["Analista QA"]
    assert CurriculumService._perfil(Candidato(headline="Otro", seniority="-"), None) == []


def test_valores_de_relleno():
    for relleno in (None, "", "-", "Otros", "otro", "No identificada", " N/A "):
        assert _es_relleno(relleno), relleno
    for valor in ("Cordoba", "Rio Cuarto", "Analista"):
        assert not _es_relleno(valor), valor
