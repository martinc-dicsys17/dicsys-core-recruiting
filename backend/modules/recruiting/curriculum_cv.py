"""Lectura del contenido curricular de un CV (texto ya extraído) para la currícula en PDF.

Recibe el texto que devuelve `CandidatoService._extraer_texto_de_archivo` (PDF digital en orden de lectura, OCR de
las páginas escaneadas, DOCX o DOC) y lo separa en secciones: perfil, experiencia laboral, formación, formación
complementaria, idiomas, proyectos, conocimientos técnicos y habilidades. Funciones puras, sin base de datos.

Criterio: **no inventar**. Todo lo que devuelve es texto literal del CV, ubicado en la sección donde el CV lo puso:
- Una experiencia se reconoce por su período (rango de fechas o una fecha suelta) y su encabezado: los renglones
  cortos pegados al período (empresa y puesto). El puesto es el renglón que nombra un rol (`headline_cv`); si no se
  puede distinguir, se conserva el orden del CV. Las tareas son los renglones que siguen hasta la próxima experiencia.
- Lo que no se puede ubicar con seguridad (renglones sueltos en el encabezado del CV, frases de la sección Educación
  que no son estudios) se omite o, si es una presentación en primera persona, va al perfil.
- Nunca se toman datos de contacto ni datos personales (DNI, fecha de nacimiento, edad, estado civil, pretensión
  salarial): la ficha es la fuente del contacto y el resto no corresponde a un CV profesional.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from backend.modules.recruiting.curriculum_pdf import Experiencia, Formacion
from backend.modules.recruiting.headline_cv import _normalizar, _primera_familia

# ------------------------------------------------------------------------------------------------- secciones

# Palabra (normalizada, sin tildes) -> tipo de sección. Un renglón es título de sección si todas sus palabras, sin
# conectores, están en este vocabulario ("Formación complementaria", "EDUCACION - LENGUAJES", "Cursos y
# certificaciones"); el tipo lo da la primera palabra que define uno.
_VOCABULARIO: Dict[str, Optional[str]] = {
    # perfil
    "perfil": "perfil", "resumen": "perfil", "summary": "perfil", "profile": "perfil", "extracto": "perfil",
    "objetivo": "perfil", "objetivos": "perfil", "presentacion": "perfil", "about": "perfil", "acerca": "perfil",
    "sobre": "perfil",
    # experiencia
    "experiencia": "exp", "experiencias": "exp", "experience": "exp", "antecedentes": "exp", "trayectoria": "exp",
    "historial": "exp", "employment": "exp", "jobs": "exp", "empleos": "exp", "empleo": "exp",
    # formación
    "educacion": "edu", "education": "edu", "estudios": "edu", "academica": "edu", "academico": "edu",
    "academic": "edu", "titulos": "edu",
    # formación complementaria
    "cursos": "cursos", "curso": "cursos", "certificaciones": "cursos", "certificacion": "cursos",
    "certifications": "cursos", "certificados": "cursos", "capacitaciones": "cursos", "capacitacion": "cursos",
    "complementaria": "cursos", "complementarias": "cursos", "complementarios": "cursos", "complementary": "cursos",
    "courses": "cursos", "training": "cursos", "licencias": "cursos",
    # idiomas
    "idiomas": "idiomas", "idioma": "idiomas", "languages": "idiomas", "lenguas": "idiomas",
    # conocimientos técnicos
    "skills": "skills", "conocimientos": "skills", "tecnologias": "skills", "herramientas": "skills",
    "stack": "skills", "tools": "skills", "tecnicas": "skills", "tecnicos": "skills", "technical": "skills",
    "informaticos": "skills",
    # habilidades (blandas o sin aclarar)
    "habilidades": "habil", "competencias": "habil", "aptitudes": "habil", "fortalezas": "habil",
    "blandas": "blandas", "soft": "blandas", "interpersonales": "blandas", "rasgos": "blandas",
    # proyectos
    "proyectos": "proyectos", "projects": "proyectos", "portfolio": "proyectos", "portafolio": "proyectos",
    # se ignoran (y lo que traen no entra a la currícula)
    "referencias": "ignorar", "references": "ignorar", "contacto": "ignorar", "contact": "ignorar",
    "personales": "ignorar", "intereses": "ignorar", "hobbies": "ignorar", "pasatiempos": "ignorar",
    "voluntariado": "ignorar", "volunteering": "ignorar", "adicional": "ignorar", "adicionales": "ignorar",
    "trabajos": "exp",
    # palabras que acompañan a un título sin definir el tipo
    "profesional": None, "profesionales": None, "laboral": None, "laborales": None, "relevante": None,
    "formacion": None, "datos": None, "informacion": None, "mi": None, "me": None, "work": None, "professional": None,
    "principales": None, "destacados": None, "destacadas": None, "relevantes": None, "top": None, "duras": None,
    "hard": None, "lenguajes": None, "tecnica": None, "otros": None, "otras": None, "programacion": None, "y": None,
    "e": None, "de": None, "del": None, "and": None, "en": None,
}
# «Formación» sola es la académica; con «complementaria» o «técnica» es otra cosa (lo decide la otra palabra)
_SOLO_FORMACION = {"formacion": "edu", "lenguajes": "skills", "professional": "exp", "work": "exp"}

_VINETA = re.compile(r"^\s*[•●▪■□◦·\-\*–—✓✔►>➢❖◆♦]\s*")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_URL = re.compile(r"https?://|www\.|linkedin\.com|github\.com|\bin/[\w-]+", re.IGNORECASE)
_SENSIBLE = re.compile(
    r"\bd\.?\s?n\.?\s?i\b|\bdocumento\s*(?:de identidad|nacional|n[o.]|:)|\bcuil\b|\bcuit\b|\bpasaporte\b|"
    r"nacimiento|\bnacid[oa]\b|\bedad\b|\banos de edad\b|estado civil|pretension(?:es)? salarial|salario pretendido|"
    r"remuneracion pretendida|\bdomicilio\b|\bdireccion\s*:|nacionalidad\s*:|\bhij[oa]s\s*:|"
    r"(?:licencia|registro) de conducir"
)
_PRIMERA_PERSONA = re.compile(
    r"^(?:me considero|me defino|soy una persona|soy un[a]? profesional|me apasiona|me gusta)"
)

# ---------------------------------------------------------------------------------------------------- fechas

_MES = (
    r"(?:ene(?:ro)?|feb(?:rero)?|mar(?:zo)?|abr(?:il)?|may(?:o)?|jun(?:io)?|jul(?:io)?|ago(?:sto)?|"
    r"sep(?:t(?:iembre)?)?|set(?:iembre)?|oct(?:ubre)?|nov(?:iembre)?|dic(?:iembre)?|jan(?:uary)?|february|march|"
    r"apr(?:il)?|june|july|aug(?:ust)?|september|october|november|dec(?:ember)?)\.?"
)
_FECHA = (
    rf"(?:\d{{1,2}}\s*/\s*\d{{1,2}}\s*/\s*(?:19|20)\d{{2}}"
    rf"|(?:{_MES})\s*(?:de\s+|del\s+|,\s*)?(?:(?:19|20)\d{{2}}|'\d{{2}})"
    rf"|\d{{1,2}}\s*[/.\-]\s*(?:19|20)\d{{2}}|(?:19|20)\d{{2}})"
)
_VIGENTE = r"(?:actualidad|actualmente|actual|presente|present|hoy|current|currently|now|la\s+fecha|en\s+curso)"
_RANGO = re.compile(
    rf"(?<![\w/]){_FECHA}\s*(?:-|–|—|―|\ba\b|\bal\b|\bhasta\b|\bto\b|\bto\s+date\b)\s*(?:{_FECHA}|{_VIGENTE})(?![\w/])",
    re.IGNORECASE,
)
_SUELTA = re.compile(rf"(?<![\w/]){_FECHA}(?![\w/])", re.IGNORECASE)
_MESES_NUM = {
    "ene": 1, "jan": 1, "feb": 2, "mar": 3, "abr": 4, "apr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "aug": 8,
    "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12, "dec": 12,
}

Clave = Tuple[int, int]  # (año, mes)


def _clave_fecha(texto: str, defecto_mes: int) -> Optional[Clave]:
    t = _normalizar(texto)
    if re.search(_VIGENTE, t):
        return (9999, 12)
    anio = re.search(r"(?:19|20)\d{2}", t)
    if not anio:
        corto = re.search(r"'(\d{2})", t)
        if not corto:
            return None
        anio_n = 2000 + int(corto.group(1))
    else:
        anio_n = int(anio.group(0))
    mes = re.search(r"[a-z]{3}", t)
    numero = re.search(r"(\d{1,2})\s*[/.\-]\s*(?:19|20)\d{2}", t)  # mm/aaaa, o el mes de dd/mm/aaaa
    if numero and 1 <= int(numero.group(1)) <= 12:
        return (anio_n, int(numero.group(1)))
    if mes and mes.group(0) in _MESES_NUM:
        return (anio_n, _MESES_NUM[mes.group(0)])
    return (anio_n, defecto_mes)


@dataclass
class _Periodo:
    texto: str  # tal como figura en el CV
    inicio: Optional[Clave]
    fin: Optional[Clave]  # None: fecha suelta (no se sabe si terminó)
    span: Tuple[int, int]


def _periodo(linea: str) -> Optional[_Periodo]:
    """Primer rango de fechas del renglón, o la primera fecha suelta."""
    m = _RANGO.search(linea)
    if m:
        partes = re.split(r"\s*(?:-|–|—|―|\ba\b|\bal\b|\bhasta\b|\bto\b)\s*", m.group(0), maxsplit=1, flags=re.I)
        inicio = _clave_fecha(partes[0], 1)
        fin = _clave_fecha(partes[1], 12) if len(partes) > 1 else None
        return _Periodo(_presentar_fecha(m.group(0)), inicio, fin, m.span())
    m = _SUELTA.search(linea)
    if m:
        clave = _clave_fecha(m.group(0), 1)
        return _Periodo(_presentar_fecha(m.group(0)), clave, None, m.span())
    return None


def _presentar_fecha(texto: str) -> str:
    """El período del CV con espacios prolijos y cada mes con mayúscula inicial ("feb 2021" -> "Feb 2021")."""
    texto = re.sub(r"\s*(-|–|—|―)\s*", " - ", " ".join(texto.split()))
    return re.sub(r"\b([a-záéíóú])([a-záéíóú]+\.?)", lambda m: m.group(1).upper() + m.group(2), texto)


# --------------------------------------------------------------------------------------------- renglones


_ACENTO_SUELTO = {"´": "́", "`": "̀", "˜": "̃", "¨": "̈", "^": "̂"}


def _limpio(linea: str) -> str:
    """Sin íconos de fuentes (área de uso privado de Unicode: FontAwesome y similares) ni espacios de más, y con las
    tildes que algunos PDF (LaTeX) guardan como un signo aparte: «Mart´ın» -> «Martín», «a˜nos» -> «años»."""
    linea = re.sub(r"[-​﻿]", "", linea.replace(" ", " "))
    linea = re.sub(
        r"([´`˜¨^])\s?([aeiouınAEIOUN])",
        lambda m: unicodedata.normalize("NFC", m.group(2).replace("ı", "i") + _ACENTO_SUELTO[m.group(1)]),
        linea,
    )
    return " ".join(linea.split())


def _es_contacto(linea: str) -> bool:
    if _EMAIL.search(linea) or _URL.search(linea):
        return True
    digitos = re.sub(r"\D", "", linea)
    # teléfono: muchos dígitos y casi nada más (un período "2019 - 2021" no es un teléfono)
    return len(digitos) >= 8 and len(re.sub(r"[\d\s()+\-./]", "", linea)) <= 3 and not _RANGO.search(linea)


def _descartable(linea: str) -> bool:
    """Contacto, datos personales, números de página o rótulos sueltos: nunca entran a la currícula."""
    n = _normalizar(linea)
    return (
        not re.search(r"[a-z0-9]", n)
        or bool(re.fullmatch(r"(?:pagina\s*)?\d{1,2}(?:\s*(?:/|de)\s*\d{1,2})?", n.strip()))
        or _es_contacto(linea)
        or bool(_SENSIBLE.search(n))
        or n.strip(" :") in {"linkedin", "github", "email", "e-mail", "mail", "telefono", "celular", "web", "portfolio"}
    )


def _sin_vineta(linea: str) -> str:
    return _VINETA.sub("", linea, count=1).strip()


def _palabras(linea: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", _normalizar(linea))


def _tipo_seccion(linea: str) -> Optional[str]:
    """Tipo de sección si el renglón es un título ("EXPERIENCIA PROFESIONAL", "E X P E R I E N C I A"), si no None."""
    texto = linea.strip().rstrip(":").strip()
    if not texto or len(texto) > 48 or re.search(r"\d", texto) or texto.endswith("."):
        return None
    tokens = texto.split()
    if len(tokens) >= 4 and sum(1 for t in tokens if len(t) == 1) / len(tokens) >= 0.6:
        # letras espaciadas: se reagrupan las palabras con los huecos dobles o, si no hay, se prueba compacto
        palabras = [_normalizar(p.replace(" ", "")) for p in re.split(r"\s{2,}", texto)]
        if len(palabras) == 1:
            compacto = _normalizar(texto.replace(" ", ""))
            for clave, tipo in _COMPACTOS.items():
                if compacto == clave:
                    return tipo
            return None
    else:
        palabras = _palabras(texto)
    if not palabras or len(palabras) > 5:
        return None
    if any(p not in _VOCABULARIO for p in palabras):
        # Un título en mayúsculas que empieza con una palabra de sección: «PROJECTS ON DATA SCIENCE»
        if texto.isupper() and len(palabras) >= 2 and _VOCABULARIO.get(palabras[0]) not in (None, "ignorar"):
            return _VOCABULARIO[palabras[0]]
        return None
    tipos = [_VOCABULARIO[p] for p in palabras if _VOCABULARIO[p]]
    if "blandas" in tipos:
        return "blandas"
    if "habil" in tipos and "skills" in tipos:
        return "skills"  # «Habilidades técnicas», «Competencias técnicas»
    if "proyectos" in tipos:
        return "proyectos"  # «Proyectos y trabajos»: no se presentan como experiencia laboral
    if tipos:
        return tipos[0]
    # solo palabras acompañantes: «Formación», «Lenguajes», «Professional experience»...
    return next((_SOLO_FORMACION[p] for p in palabras if p in _SOLO_FORMACION), None)


# Títulos con letras espaciadas sin huecos dobles entre palabras ("P E R F I L P R O F E S I O N A L")
_COMPACTOS = {
    "perfil": "perfil", "perfilprofesional": "perfil", "resumen": "perfil", "resumenprofesional": "perfil",
    "sobremi": "perfil", "acercademi": "perfil", "experiencia": "exp", "experiencialaboral": "exp",
    "experienciaprofesional": "exp", "formacion": "edu", "formacionacademica": "edu", "educacion": "edu",
    "estudios": "edu", "formacioncomplementaria": "cursos", "cursos": "cursos", "certificaciones": "cursos",
    "idiomas": "idiomas", "skills": "skills", "conocimientos": "skills", "habilidades": "habil",
    "competencias": "habil", "proyectos": "proyectos", "referencias": "ignorar", "contacto": "ignorar",
}

# ------------------------------------------------------------------------------------------------ resultado


@dataclass
class CvAnalizado:
    """Lo que el CV dice, por sección. Todo es texto literal del documento."""

    titulo: Optional[str] = None  # título profesional del encabezado ("Especialista BI")
    resumen: List[str] = field(default_factory=list)
    experiencias: List[Experiencia] = field(default_factory=list)
    formacion: List[Formacion] = field(default_factory=list)
    complementaria: List[str] = field(default_factory=list)
    idiomas: List[str] = field(default_factory=list)
    proyectos: List[Experiencia] = field(default_factory=list)  # con la misma estructura que una experiencia
    tecnologias: List[Tuple[Optional[str], str]] = field(default_factory=list)  # (rótulo del CV, tecnología)
    habilidades: List[str] = field(default_factory=list)
    habilidades_sin_aclarar: List[str] = field(default_factory=list)  # de «Habilidades»: técnicas o blandas


def _secciones(lineas: List[str]) -> List[Tuple[str, List[str]]]:
    """[(tipo, renglones)] en el orden del CV; lo anterior al primer título es el «encabezado»."""
    secciones: List[Tuple[str, List[str]]] = [("encabezado", [])]
    for linea in lineas:
        # «IDIOMAS: Español Nativo | Inglés Intermedio»: título y contenido en el mismo renglón
        rotulo, _, resto = linea.partition(":")
        tipo = _tipo_seccion(linea)
        if tipo and secciones[-1][0] == "exp" and linea.rstrip().endswith(":"):
            tipo = None  # «Proyectos:» o «Logros:» dentro de una experiencia es un rótulo de sus tareas
        if tipo:
            secciones.append((tipo, []))
        elif (
            resto.strip()
            and (tipo_rotulo := _tipo_seccion(rotulo))
            and tipo_rotulo != "exp"
            # «Lenguajes: Python, Java» dentro de los conocimientos es el rótulo de un grupo, no otra sección
            and not (tipo_rotulo in ("skills", "habil") and secciones[-1][0] in ("skills", "habil"))
        ):
            secciones.append((tipo_rotulo, [resto.strip()]))
        else:
            secciones[-1][1].append(linea)
    return [(t, r) for t, r in secciones if r]


# ------------------------------------------------------------------------------------------------- unión


def _termina_frase(texto: str) -> bool:
    return bool(re.search(r"[.!?:;)]\s*$", texto))


def _items(lineas: List[str], partir_cortos: bool = False) -> List[str]:
    """Renglones unidos en ítems: una viñeta empieza un ítem; un renglón que sigue una frase sin terminar (o que
    empieza en minúscula) la continúa. Con `partir_cortos`, cada renglón corto es su propio ítem (listas de cursos)."""
    items: List[str] = []
    abierto = False  # el último ítem admite continuación
    for linea in lineas:
        es_vineta = bool(_VINETA.match(linea)) and len(_sin_vineta(linea)) > 0
        texto = _sin_vineta(linea) if es_vineta else linea
        if not texto:
            continue
        anterior = items[-1] if items else ""
        continua = bool(items) and not es_vineta and (
            # «(Stored Procedures)» / «para automatizar...»: la minúscula sigue la frase si no terminó con punto
            texto[0].islower() and not re.search(r"[.!?]\s*$", anterior)
            # «...Developed by Udemy Academy. Status:» / «Completed (Certified)»
            or len(anterior) > 40 and anterior.rstrip().endswith(":")
            or abierto and not (partir_cortos and len(anterior) < 70)
        )
        if continua and texto[0].islower() and re.search(r"[a-záéíóúñ]-$", anterior):
            items[-1] = f"{anterior[:-1]}{texto}"  # palabra cortada con guion: «containeriza-» / «tion»
        elif continua:
            items[-1] = f"{items[-1]} {texto}"
        else:
            items.append(texto)
        abierto = not _termina_frase(items[-1])
    return [i.strip() for i in items if i.strip()]


def _parrafos(lineas: List[str]) -> List[str]:
    """Renglones de un texto corrido unidos en párrafos (corta donde termina una oración)."""
    parrafos: List[str] = []
    for linea in lineas:
        texto = _sin_vineta(linea)
        if parrafos and not re.search(r"[.!?]\s*[\"”»]?\s*$", parrafos[-1]):
            parrafos[-1] = f"{parrafos[-1]} {texto}"
        else:
            parrafos.append(texto)
    return parrafos


# ------------------------------------------------------------------------------------------------- casing


_CONECTORES = {"de", "del", "en", "y", "e", "la", "el", "los", "las", "para", "con", "a", "o", "u", "of", "and", "in"}


def _sin_mayusculas_sostenidas(texto: str) -> str:
    """«ANALISTA DE DATOS» -> «Analista de Datos»; las siglas cortas quedan (BI, QA, SAP). Si no está todo en
    mayúsculas, se deja como está."""
    letras = [c for c in texto if c.isalpha()]
    if not letras or any(c.islower() for c in letras):
        return texto
    palabras = []
    for i, p in enumerate(texto.split()):
        base = re.sub(r"[^\w]", "", p).lower()
        if i > 0 and base in _CONECTORES:
            palabras.append(p.lower())
        elif len(re.sub(r"[^\w]", "", p)) <= 3:
            palabras.append(p)
        else:
            palabras.append(p[:1] + p[1:].lower())
    return " ".join(palabras)


# --------------------------------------------------------------------------------------------- experiencia

# «Empresa: X» y también «Empresa X» (sin dos puntos, como lo escriben algunos CV); las otras palabras solo con
# separador: en «Compañía Argentina de Servicios S.A.» o «Company Labs» son parte del nombre de la empresa
_ROTULO_EMPRESA = re.compile(
    r"^(?:empresa\s*[:\-–]?|(?:compa[nñ](?:y|[ií]a)|organizaci[oó]n|employer)\s*[:\-–])\s*", re.I
)
_ROTULO_PUESTO = re.compile(r"^(?:puesto|cargo|rol|posicion|position|role|title)\s*[:\-–]\s*", re.I)
_PALABRAS_ROL = re.compile(
    r"\b(?:analista|analyst|desarrollador[a]?|developer|programador[a]?|ingenier[oa]|engineer|lider|lead|leader|"
    r"jefe|jefa|gerente|manager|coordinador[a]?|consultor[a]?|consultant|especialista|specialist|referente|"
    r"responsable|administrador[a]?|administrator|tecnic[oa]|technician|asistente|assistant|pasante|practicante|"
    r"intern|trainee|arquitect[oa]|architect|tester|qa|scrum|owner|director[a]?|supervisor[a]?|operador[a]?|"
    r"soporte|support|docente|profesor[a]?|vendedor[a]?|auxiliar|encargad[oa]|ejecutiv[oa]|representante|"
    r"cientific[oa]|scientist|devops|sre|dba|freelance|freelancer|founder|fundador[a]?|cofundador[a]?|"
    r"chief|cto|ceo|implementador[a]?|contador[a]?|accountant|abogad[oa]|disenador[a]?|designer|"
    r"senior|semi senior|semisenior|ssr|junior|jr|sr|recepcionista|cajer[oa]|enfermer[oa]|moz[oa]|chofer|"
    r"cociner[oa]|repositor[a]?|operari[oa]|secretari[oa]|administrativ[oa]|telefonista|medic[oa]|maestr[oa]|"
    r"electricista|mecanic[oa]|camarer[oa]|emplead[oa])\b"
)
# Primera palabra que indica una organización («Hotel Central», «Clínica del Sol»): esa parte es la empresa
_INDICIO_EMPRESA = re.compile(
    r"^(?:hotel|grupo|banco|estudio|consultora|clinica|hospital|sanatorio|universidad|colegio|escuela|instituto|"
    r"supermercado|cooperativa|laboratorio|agencia|fundacion|municipalidad|ministerio|industrias|distribuidora|"
    r"farmacia|compania|corporacion|asociacion)\b"
)
# Razón social al final («Grupo Litoral S.A.», «Pampa SRL», «Nubeteca Inc»): esa parte es la empresa
_RAZON_SOCIAL = re.compile(
    r"\b(?:s\.?\s?a\.?|s\.?\s?r\.?\s?l\.?|s\.?\s?a\.?\s?s\.?|inc\.?|ltd[a]?\.?|llc\.?|corp\.?)$", re.I
)
_SEPARADORES = re.compile(r"\s+[|•·–—]\s+|\s+-\s+|\s*\|\s*|\s{3,}")


def _fuerza_rol(texto: str) -> int:
    """2: nombra un rol del catálogo de perfiles (headline_cv); 1: tiene una palabra de cargo; 0: ninguna."""
    n = _normalizar(texto)
    if _primera_familia(n) is not None:
        return 2
    return 1 if _PALABRAS_ROL.search(n) else 0


def _es_rol(texto: str) -> bool:
    return _fuerza_rol(texto) > 0


_SUFIJO_EMPRESA = re.compile(
    r"(?:\bs\.\s?a\.|\bs\.\s?r\.\s?l\.|\bs\.\s?a\.\s?s\.|\binc\.|\bltd\.|\bllc\.|\bcorp\.|\)\.)$", re.I
)


# «Lima, Perú», «Córdoba, Argentina», «Buenos Aires, AR»: ciudad y país, sin cifras
_PARTE_LUGAR = r"[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ.]*(?: [\wÁÉÍÓÚÑáéíóúñ.]+){0,2}"
_LUGAR = re.compile(rf"^{_PARTE_LUGAR}, {_PARTE_LUGAR}\.?$")


def _es_encabezado(linea: str) -> bool:
    """Renglón que puede ser empresa o puesto: corto, sin viñeta, que no termina como una oración (salvo una razón
    social: «DICSYS S.A.»)."""
    texto = linea.strip()
    return (
        bool(texto)
        and not _VINETA.match(texto)
        and len(texto) <= 90
        and (not re.search(r"[.,;]\s*$", texto) or bool(_SUFIJO_EMPRESA.search(texto)))
        and not texto[0].islower()
        and len(texto.split()) <= 12
        and texto.count(",") <= 2  # «Gestión de componentes, backups, nivelaciones, etc.» es una tarea
        and not re.search(r"\betc\b", texto, re.I)
    )


def _sin_periodo(linea: str, periodo: _Periodo) -> str:
    a, b = periodo.span
    texto = re.sub(r"^[\s|,:;()\-–—]+|[\s|,:;(\-–—]+$", "", f"{linea[:a]} {linea[b:]}").strip()
    return re.sub(r"\(\s*\)", "", texto).strip()


def _es_ancla(linea: str, periodo: _Periodo) -> bool:
    """El período encabeza una experiencia: renglón corto y sin viñeta, que no es una oración con un año adentro."""
    if _VINETA.match(linea) or len(linea) > 120:
        return False
    resto = _sin_periodo(linea, periodo)
    return not resto or (len(resto) <= 80 and not resto.endswith(".") and not resto[0].islower())


def _partes_encabezado(lineas: List[str], periodo: _Periodo, indice_periodo: int) -> List[str]:
    """Los textos del encabezado de una experiencia sin el período ni separadores sueltos."""
    partes: List[str] = []
    for k, linea in enumerate(lineas):
        if k == indice_periodo:
            a, b = periodo.span
            linea = f"{linea[:a]}  {linea[b:]}"
        for parte in _SEPARADORES.split(linea):
            parte = re.sub(r"^[\s|,:;()\-–—]+|[\s|,:;(\-–—]+$", "", parte)
            parte = re.sub(r"\(\s*\)", "", parte).strip()
            if parte and re.search(r"[A-Za-zÀ-ÿ]", parte):
                partes.append(parte)
    return partes


def _empresa_y_puesto(partes: List[str]) -> Tuple[Optional[str], Optional[str], List[str]]:
    """(empresa, puesto, resto). Un rótulo explícito manda; si no, el puesto es la parte que nombra un rol y la
    empresa la primera que no; sin forma de distinguir, se respeta el orden del CV (primera, segunda)."""
    empresa = puesto = None
    resto: List[str] = []
    libres: List[str] = []
    separadas: List[str] = []
    for parte in partes:
        # «Data Engineer at Siimpl», «Developer @ Globant»
        m = re.match(r"^(.+?)\s+(?:at|@)\s+(.+)$", parte)
        if m and _es_rol(m.group(1)) and not _es_rol(m.group(2)):
            separadas.extend([m.group(1), m.group(2)])
        else:
            separadas.append(parte)
    for parte in separadas:
        if _ROTULO_EMPRESA.match(parte) and _ROTULO_EMPRESA.sub("", parte).strip():
            empresa = empresa or _ROTULO_EMPRESA.sub("", parte).strip()
        elif _ROTULO_PUESTO.match(parte):
            puesto = puesto or _ROTULO_PUESTO.sub("", parte).strip()
        else:
            libres.append(parte)
    if empresa is None and len(libres) > 1:
        razon = next((p for p in libres if _RAZON_SOCIAL.search(p.strip())), None) or next(
            (p for p in libres if _INDICIO_EMPRESA.match(_normalizar(p))), None
        )
        if razon:
            empresa = razon
            libres.remove(razon)
    if puesto is None and libres:
        fuerza = max(_fuerza_rol(p) for p in libres)
        if fuerza:
            puesto = next(p for p in libres if _fuerza_rol(p) == fuerza)
            libres.remove(puesto)
    if empresa is None and libres:
        empresa = min(libres, key=_fuerza_rol)  # la primera sin palabras de cargo
        libres.remove(empresa)
    if puesto is None and libres:
        puesto = libres.pop(0)
    resto = libres
    return empresa, (_sin_mayusculas_sostenidas(puesto) if puesto else None), resto


def _experiencias(lineas: List[str]) -> List[Experiencia]:
    unidas: List[str] = []
    for linea in (l for l in lineas if not _descartable(l)):
        # Un puesto partido en renglones («Python Developer /» / «Data Scientist /» / «Data Engineer»)
        if unidas and re.search(r"(?:[/&]|\s-|\by|\band)\s*$", unidas[-1]) and not _VINETA.match(linea):
            unidas[-1] = f"{unidas[-1]} {linea}"
        else:
            unidas.append(linea)
    lineas = unidas
    periodos = {i: p for i, l in enumerate(lineas) if (p := _periodo(l)) and _es_ancla(l, p)}
    # Un período es ancla de una experiencia; el encabezado son los renglones cortos pegados a él
    anclas: List[Tuple[int, int, int]] = []  # (inicio del encabezado, índice del período, fin del encabezado)
    ocupado = -1
    for i in sorted(periodos):
        if i <= ocupado:
            continue
        inicio = i
        while inicio - 1 > ocupado and i - (inicio - 1) <= 2 and _es_encabezado(lineas[inicio - 1]) and (
            inicio - 1 not in periodos
        ):
            inicio -= 1
        fin = i
        previos = _partes_encabezado(lineas[inicio : i + 1], periodos[i], i - inicio)
        if not previos:
            # El período va primero («01/07/2022 - 31/12/2024» / empresa / puesto): hasta tres renglones de
            # encabezado, hasta el que nombra el rol. Los renglones sin rol anteriores son la empresa partida en dos
            # («Comisión Nacional de Actividades» / «Espaciales (CONAE).»).
            while fin + 1 < len(lineas) and fin - i < 3 and fin + 1 not in periodos and _es_encabezado(lineas[fin + 1]):
                fin += 1
                if _es_rol(lineas[fin]):
                    break
            if fin - i == 3 and not _es_rol(lineas[fin]):
                fin -= 1  # el tercer renglón solo entra si es el puesto
            if fin - i == 3 and _es_rol(lineas[fin]) and not any(_es_rol(l) for l in lineas[i + 1 : fin]):
                lineas[i + 1 : i + 3] = [f"{lineas[i + 1]} {lineas[i + 2]}", ""]
        elif fin + 1 < len(lineas) and fin + 1 not in periodos and _es_encabezado(lineas[fin + 1]):
            # después del período, como mucho un renglón y solo si nombra un rol que al encabezado le falta
            siguiente = lineas[fin + 1]
            if _es_rol(siguiente) and not any(_es_rol(p) for p in previos) and len(siguiente) <= 70:
                fin += 1
            elif (
                len(previos) == 1 and _es_rol(previos[0]) and not _es_rol(siguiente) and len(siguiente.split()) <= 6
            ):
                # «Product Owner  Jun 2025 – Presente» / «BANCO DE CREDITO DEL PERÚ» / «Lima, Perú»
                fin += 1
                if fin + 1 < len(lineas) and fin + 1 not in periodos and _LUGAR.match(lineas[fin + 1]):
                    fin += 1
        anclas.append((inicio, i, fin))
        ocupado = fin
    experiencias: List[Experiencia] = []
    for k, (inicio, i, fin) in enumerate(anclas):
        hasta = anclas[k + 1][0] if k + 1 < len(anclas) else len(lineas)
        partes = _partes_encabezado(lineas[inicio : fin + 1], periodos[i], i - inicio)
        empresa, puesto, resto = _empresa_y_puesto(partes)
        items = _items(lineas[fin + 1 : hasta])
        # Lo que quedó del encabezado (ubicación, modalidad, cliente) va primero, como en la ficha de referencia
        experiencias.append(
            Experiencia(
                empresa=empresa,
                puesto=puesto,
                periodo=periodos[i].texto,
                detalle=resto,
                tareas=items,
                inicio=periodos[i].inicio,
                fin=periodos[i].fin,
            )
        )
    if not anclas and lineas:
        # Sin fechas no hay forma segura de separar experiencias: el texto va completo, sin encabezados inventados
        items = _items(lineas)
        if items:
            experiencias.append(Experiencia(empresa=None, puesto=None, periodo=None, detalle=[], tareas=items))
    else:
        # Lo anterior a la primera experiencia (una introducción) se agrega a ella para no perderlo
        previo = _items(lineas[: anclas[0][0]]) if anclas else []
        if previo and experiencias:
            experiencias[0].tareas = previo + experiencias[0].tareas
    return _ordenadas(experiencias)


def _ordenadas(experiencias: List[Experiencia]) -> List[Experiencia]:
    """De la más reciente a la más antigua cuando todas tienen fecha; si no, el orden del CV (que ya suele serlo)."""
    if len(experiencias) < 2 or any(e.inicio is None for e in experiencias):
        return experiencias
    return sorted(experiencias, key=lambda e: (e.fin or e.inicio, e.inicio), reverse=True)


# ------------------------------------------------------------------------------------------------ formación

_INSTITUCION = re.compile(
    r"universi|facultad|instituto|institute|escuela|school|colegio|college|academia|academy|\butn\b|\buba\b|\bunc\b|"
    r"\bunlp\b|\bunnoba\b|\bunla\b|\bitba\b|\bucc\b|\bues21\b|siglo 21|coderhouse|udemy|platzi|coursera|edx|"
    r"digital house|alura|henry|\bispc\b|\bisft\b|\bies\b|\bcfp\b|\bfundacion\b"
)
_TITULO = re.compile(
    r"ingenier|licenciad|licenciatura|tecnicatura|tecnic[oa]\b|analista|carrera|titulo|bachiller|secundari|master|"
    r"maestria|magister|posgrado|postgrado|doctorado|diplomatura|profesorado|grado\b|degree|bachelor|engineering|"
    r"estudiante|en curso|perito|contador"
)


def _formacion(lineas: List[str]) -> Tuple[List[Formacion], List[str], List[str]]:
    """(estudios, frases de presentación que estaban en la sección, idiomas que estaban en la sección)."""
    estudios: List[Formacion] = []
    presentacion: List[str] = []
    idiomas: List[str] = []
    actual: Optional[Dict] = None

    def cerrar():
        if actual and (actual["lineas"] or actual["periodo"]):
            estudios.append(_formacion_de(actual["lineas"], actual["periodo"]))

    for linea in _items([l for l in lineas if not _descartable(l)], partir_cortos=True):
        n = _normalizar(linea)
        if _es_idioma(linea):
            idiomas.append(linea)
            continue
        if _PRIMERA_PERSONA.match(n):
            presentacion.append(linea)
            continue
        if len(linea) > 160:
            continue  # una frase larga en Educación no es un estudio
        periodo = _periodo(linea)
        texto = _sin_periodo(linea, periodo) if periodo else linea
        es_inst, es_tit = bool(_INSTITUCION.search(n)), bool(_TITULO.search(n))
        nueva = actual is None or (
            (es_inst and actual["inst"]) or (es_tit and actual["tit"]) or (actual["periodo"] and not texto)
        )
        if actual is not None and actual["periodo"] and texto and not (es_inst or es_tit):
            nueva = nueva or len(actual["lineas"]) >= 2
        if nueva:
            cerrar()
            actual = {"lineas": [], "periodo": None, "inst": False, "tit": False}
        if texto:
            actual["lineas"].append(texto)
        actual["inst"] = actual["inst"] or es_inst
        actual["tit"] = actual["tit"] or es_tit
        if periodo and not actual["periodo"]:
            actual["periodo"] = periodo
    cerrar()
    return estudios, presentacion, idiomas


def _formacion_de(lineas: List[str], periodo: Optional[_Periodo]) -> Formacion:
    """Institución primero (como en la ficha de referencia) si se reconoce; si no, el orden del CV."""
    if len(lineas) == 1:
        # «Tecnicatura en ... – Instituto Superior ... – En curso»: título e institución en un solo renglón
        partes = [p.strip() for p in re.split(r"\s+[–—|]\s+|\s+-\s+", lineas[0]) if p.strip()]
        if len(partes) > 1 and any(_INSTITUCION.search(_normalizar(p)) for p in partes):
            lineas = partes
    instituciones =[l for l in lineas if _INSTITUCION.search(_normalizar(l)) or re.fullmatch(r"[A-ZÁÉÍÓÚÑ]{3,10}", l)]
    principal = instituciones[0] if instituciones else (lineas[0] if lineas else "")
    resto = [_sin_mayusculas_sostenidas(l) for l in lineas if l != principal]
    return Formacion(
        institucion=principal or None,
        detalle=resto,
        periodo=periodo.texto if periodo else None,
    )


# -------------------------------------------------------------------------------------- idiomas y listados

_IDIOMAS = re.compile(
    r"^(?:espanol|castellano|ingles|english|spanish|portugues|portuguese|frances|french|italiano|italian|aleman|"
    r"german|chino|mandarin|chinese|japones|japanese|ruso|russian|arabe|hebreo|catalan|guarani|coreano|neerlandes)\b"
)
_NIVEL = re.compile(
    r"nativ|materna|bilingue|basico|basic|elemental|intermedi|intermediate|avanzad|advanced|fluid|fluent|"
    r"conversacional|tecnico|technical|lectura|escritura|oral|profesional|\b[abc][12]\b|first|fce|cae|toefl|ielts"
)


def _es_idioma(texto: str) -> bool:
    n = _normalizar(texto).strip()
    return bool(_IDIOMAS.match(n)) and (bool(_NIVEL.search(n)) or len(n.split()) <= 2) and len(n) <= 70


def _partir_lista(texto: str) -> List[str]:
    """«SQL | Excel | Power Bi», «Python, Pandas, Numpy», «Inglés: Intermedio» (no se parte por «:»)."""
    partes = re.split(r"\s*[|•·;]\s*|,\s+(?![^()]*\))", texto)
    salida = []
    for parte in partes:
        parte = parte.strip(" .-–,")
        if parte.startswith("(") and parte.endswith(")"):
            salida.extend(_partir_lista(parte[1:-1].replace(",", ", ")))  # «(matplotlib, seaborn)»
        elif parte:
            salida.append(parte.strip("()") if parte.count("(") != parte.count(")") else parte)
    return [p for p in salida if p]


def _listado(lineas: List[str]) -> List[Tuple[Optional[str], str]]:
    """Ítems de una lista de conocimientos con su rótulo, si el CV lo trae («Lenguajes: Python, Java»)."""
    salida: List[Tuple[Optional[str], str]] = []
    rotulo: Optional[str] = None
    unidas: List[str] = []
    for linea in lineas:
        # Una lista separada por comas que sigue en el renglón siguiente («..., Power» / «Automate, Power Apps»)
        nuevo_rotulo = re.match(r"^[^:,\d]{2,40}:", _sin_vineta(linea))  # «Bases de datos: ...» empieza otra lista
        if (
            unidas
            and unidas[-1].count(",") >= 2
            and not re.search(r"[,|;:]\s*$", unidas[-1])
            and "," in linea
            and not nuevo_rotulo
            and not _VINETA.match(linea)
        ):
            unidas[-1] = f"{unidas[-1]} {linea}"
        else:
            unidas.append(linea)
    for linea in unidas:
        if _descartable(linea):
            continue
        texto = _sin_vineta(linea)
        cabeza, sep, cola = texto.partition(":")
        if sep and len(cabeza) <= 40 and not re.search(r"\d", cabeza):
            rotulo = _sin_mayusculas_sostenidas(cabeza.strip()) or None
            texto = cola.strip()
            if not texto:
                continue
        for item in _partir_lista(texto):
            salida.append((rotulo, item))
    return salida


# -------------------------------------------------------------------------------------------------- análisis


def _es_nombre(linea: str, nombre_completo: str) -> bool:
    nombre = set(_palabras(nombre_completo))
    palabras = _palabras(linea)
    return bool(palabras) and len(palabras) <= 6 and set(palabras) <= nombre and len(set(palabras) & nombre) >= 1


def _encabezado(lineas: List[str], nombre_completo: str) -> Tuple[Optional[str], List[str]]:
    """(título profesional, párrafos de presentación) del bloque anterior al primer título de sección."""
    utiles = [l for l in lineas if not _descartable(l)]
    titulo = None
    for k, linea in enumerate(utiles):
        if _es_nombre(linea, nombre_completo):
            siguiente = next((l for l in utiles[k + 1 :] if not _es_nombre(l, nombre_completo)), None)
            if siguiente and len(siguiente) <= 60 and not re.search(r"\d", siguiente) and _es_rol(siguiente):
                titulo = siguiente
            break
    if titulo is None:
        titulo = next(
            (l for l in utiles if len(l) <= 60 and not re.search(r"\d", l) and _primera_familia(_normalizar(l))),
            None,
        )
    largos = [l for l in utiles if len(l) >= 60 or _PRIMERA_PERSONA.match(_normalizar(l))]
    presentacion = _parrafos(largos) if len(" ".join(largos)) >= 120 else []
    return (_sin_mayusculas_sostenidas(titulo).strip(" -|") if titulo else None), presentacion


def _sin_repetir(textos: List[str]) -> List[str]:
    vistos, salida = set(), []
    for t in textos:
        clave = " ".join(_palabras(t))
        if clave and clave not in vistos:
            vistos.add(clave)
            salida.append(t)
    return salida


def analizar_cv(texto: str, nombre_completo: str = "") -> CvAnalizado:
    """Secciones del CV a partir de su texto. Un texto vacío da un resultado vacío."""
    lineas = [l for l in (_limpio(x) for x in (texto or "").splitlines()) if l]
    resultado = CvAnalizado()
    perfil: List[str] = []
    for tipo, renglones in _secciones(lineas):
        if tipo == "encabezado":
            resultado.titulo, presentacion = _encabezado(renglones, nombre_completo)
            perfil.extend(presentacion)
        elif tipo == "perfil":
            utiles = []
            for k, l in enumerate(renglones):
                if _descartable(l):
                    continue
                vecino_contacto = any(
                    0 <= j < len(renglones) and _es_contacto(renglones[j]) for j in (k - 1, k + 1)
                )
                if vecino_contacto and len(l) <= 40 and not _termina_frase(l):
                    continue  # la ciudad junto al email y el teléfono
                utiles.append(l)
            perfil.extend(_parrafos(utiles))
        elif tipo == "exp":
            resultado.experiencias.extend(_experiencias(renglones))
        elif tipo == "edu":
            estudios, presentacion, idiomas = _formacion(renglones)
            resultado.formacion.extend(estudios)
            perfil.extend(presentacion)
            resultado.idiomas.extend(idiomas)
        elif tipo == "cursos":
            cursos: List[str] = []
            for item in _items([l for l in renglones if not _descartable(l)], partir_cortos=True):
                if _LUGAR.match(item):
                    continue  # «Lima, Perú» suelto: no aporta al curso
                if cursos and (re.fullmatch(r"(?:19|20)\d\d", item) or item.isupper() and len(item.split()) <= 5):
                    cursos[-1] = f"{cursos[-1].rstrip('.')} – {item}"  # año o institución del curso anterior
                    continue
                cursos.append(item)
            for item in cursos:
                (resultado.idiomas if _es_idioma(item) else resultado.complementaria).append(item)
        elif tipo == "idiomas":
            # Solo renglones que nombran un idioma: si el CV sigue con un título que no se reconoció, lo que viene
            # después no se toma como idioma
            for l in renglones:
                if _descartable(l):
                    continue
                anterior = False  # «Inglés (B2) - Lectura técnica, conversación intermedia»: la coma no parte
                for item in _partir_lista(_sin_vineta(l)):
                    if _es_idioma(item):
                        resultado.idiomas.append(item)
                        anterior = True
                    elif anterior and _NIVEL.search(_normalizar(item)):
                        resultado.idiomas[-1] += f", {item}"
        elif tipo == "proyectos":
            resultado.proyectos.extend(_experiencias(renglones))
        elif tipo == "blandas":
            resultado.habilidades.extend(item for _, item in _listado(renglones) if len(item.split()) <= 7)
        elif tipo in ("skills", "habil"):
            for rotulo, item in _listado(renglones):
                if _es_idioma(item):
                    resultado.idiomas.append(item)
                elif len(item) > 60 or len(item.split()) > 7:
                    continue  # una frase no es una tecnología ni una habilidad
                elif tipo == "skills":
                    resultado.tecnologias.append((rotulo, item))
                elif rotulo and _tipo_seccion(rotulo) == "skills":
                    resultado.tecnologias.append((None, item))
                elif rotulo and _tipo_seccion(rotulo) == "idiomas":
                    resultado.idiomas.append(item)
                else:
                    resultado.habilidades_sin_aclarar.append(item)
    resultado.resumen = _sin_repetir(perfil)
    resultado.habilidades = _sin_repetir(resultado.habilidades)
    resultado.complementaria = _sin_repetir(resultado.complementaria)
    resultado.idiomas = _sin_repetir([_sin_mayusculas_sostenidas(i) for i in resultado.idiomas])
    return resultado
