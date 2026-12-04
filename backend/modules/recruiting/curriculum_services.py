"""Currícula en PDF de un candidato (GET /recruiting/candidatos/{id}/curriculum).

La fuente principal es el CV adjunto del candidato: se descarga del storage, se extrae su texto con el mismo mecanismo
de la carga de CV (`CandidatoService._extraer_texto_de_archivo`: texto digital del PDF, OCR de las páginas escaneadas,
DOCX y DOC) y `curriculum_cv.analizar_cv` lo separa en perfil, experiencia, formación, cursos, idiomas, proyectos y
conocimientos. Se combina con la ficha (contacto, puesto, seniority, skills y habilidades) sin repetir: las skills de
la ficha mandan y una tecnología del CV que ya está en la ficha (por nombre o sinónimo del catálogo) no se agrega.

Sin CV, o si el archivo no se puede leer, la currícula sale solo con la ficha. Nunca entran DNI, fecha de nacimiento,
pretensión salarial, fuente, estado, blacklist ni identificadores (el analizador además descarta esos renglones del
CV).

El acceso es el de la ficha (`CandidatoService.get_ficha`): empresa activa del JWT, visibilidad por grupo y candidatos
anónimos; un candidato de otra empresa responde 404.
"""

import hashlib
import logging
import os
import re
import threading
import unicodedata
import uuid
from collections import OrderedDict
from typing import Dict, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.modules.recruiting.curriculum_cv import CvAnalizado, analizar_cv
from backend.modules.recruiting.curriculum_pdf import DatosCurriculum, generar_pdf
from backend.modules.recruiting.headline_cv import _CONDICION, _GENERICO, _OTRO, _normalizar, _primera_familia
from backend.modules.recruiting.models import Candidato, Ciudad, Provincia, RecruitingHabilidad, RecruitingSkill
from backend.modules.recruiting.services import CandidatoService
from backend.modules.usuarios.models import Usuario

logger = logging.getLogger(__name__)

MENSAJE_ERROR_CURRICULUM = "No se pudo generar la currícula. Intentá nuevamente"
GRUPO_SIN_CATEGORIA = "Otras tecnologías"
_ORDEN_CATEGORIAS = ("Desarrollo", "Bases de Datos", "Data & Analytics", "Cloud & DevOps", "QA & Testing")
# Valores de relleno de la ficha que no son una ubicación ni un puesto
_RELLENO = {"otro", "otros", "otra", "otras", "no identificada", "no identificado", "sin datos", "-", "n/a"}
# Rótulos de grupo que un CV escribe como un ítem más («Programming languages» / «Python»)
_PALABRAS_ROTULO = {
    "programming", "programacion", "languages", "lenguajes", "lenguaje", "software", "tools", "herramientas", "stack",
    "ds", "visualization", "visualizacion", "scientific", "libraries", "librerias", "bibliotecas", "version",
    "control", "system", "systems", "databases", "database", "bases", "base", "de", "datos", "deployment", "cloud",
    "platforms", "plataformas", "others", "otros", "otras", "high", "performance", "computing", "frameworks",
    "framework", "metodologias", "methodologies", "and", "y", "&", "tecnologias", "technologies", "data", "devops",
    "testing", "front", "back", "end", "frontend", "backend", "web", "mobile", "ide", "ides", "sistemas", "operativos",
    "operating",
}
_PALABRAS_BLANDAS = (
    "equipo", "comunicaci", "liderazgo", "proactiv", "responsab", "adaptab", "resolucion", "organizaci", "empat",
    "aprendizaje", "creativ", "negociaci", "compromiso", "flexib", "autonom", "iniciativa", "pensamiento", "teamwork",
    "communication", "leadership", "problem solving", "critical", "time management", "colaboraci",
)

# Texto ya extraído por contenido de archivo: el OCR de un CV escaneado tarda segundos y la currícula se puede pedir
# varias veces seguidas. Por proceso y acotado; se pierde al reiniciar, que es lo esperado.
_CACHE_TEXTO: "OrderedDict[str, str]" = OrderedDict()
_CACHE_MAXIMO = 32
_CACHE_CANDADO = threading.Lock()


def _texto(valor: Optional[str]) -> Optional[str]:
    limpio = " ".join((valor or "").split())
    return limpio or None


def _sin_repetidos(valores) -> List[str]:
    """Los textos no vacíos en su orden, sin repetir (sin distinguir mayúsculas)."""
    vistos, resultado = set(), []
    for valor in valores if isinstance(valores, list) else []:
        limpio = _texto(valor) if isinstance(valor, str) else None
        if limpio and limpio.casefold() not in vistos:
            vistos.add(limpio.casefold())
            resultado.append(limpio)
    return resultado


def _normal(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto.casefold()).encode("ascii", "ignore").decode("ascii")
    return " ".join(re.findall(r"[a-z0-9+#]+", sin_tildes))


def _contiene(texto: str, frase: str) -> bool:
    """La frase (normalizada) aparece entera dentro del texto (normalizado), por palabras."""
    return bool(frase) and f" {frase} " in f" {texto} "


def _es_relleno(valor: Optional[str]) -> bool:
    # Se compara normalizado de los dos lados: «N/A» queda «n a», igual que el «n/a» de la lista
    normal = _normal(valor or "")
    return not normal or normal in {_normal(r) for r in _RELLENO}


# Palabras de cargo o de nivel: no distinguen un título de otro («Especialista BI» y «BI Analyst» dicen lo mismo)
_PALABRAS_CARGO = {
    "especialista", "specialist", "analista", "analyst", "desarrollador", "desarrolladora", "developer", "engineer",
    "ingeniero", "ingeniera", "programador", "programadora", "de", "del", "en", "y", "e", "and", "of", "the", "la",
    "el", "senior", "semi", "semisenior", "junior", "sr", "ssr", "jr", "trainee",
}


def _familia(titulo: str) -> Optional[str]:
    """Familia de rol del título, con el mismo reconocedor que asigna el puesto en la carga de CV (castellano e
    inglés: «Backend Developer» y «Desarrollador Backend» son la misma)."""
    encontrada = _primera_familia(_normalizar(titulo))
    return encontrada[1] if encontrada else None


def _titulo_equivalente(titulo_cv: str, puesto: str) -> bool:
    """True si el título del CV no agrega nada al puesto de la ficha: lo repite o lo contiene, es la misma familia de
    rol (traducción o sinónimo), es un título genérico frente a un puesto con rol, o todas sus palabras distintivas ya
    están en el puesto."""
    normal_cv, normal_puesto = _normal(titulo_cv), _normal(puesto)
    if _contiene(normal_cv, normal_puesto) or _contiene(normal_puesto, normal_cv):
        return True
    familia_cv, familia_puesto = _familia(titulo_cv), _familia(puesto)
    if familia_cv and familia_cv == familia_puesto and familia_cv not in (_GENERICO, _OTRO, _CONDICION):
        return True
    if familia_cv == _GENERICO and familia_puesto not in (None, _OTRO):
        return True  # «Software Engineer» frente a «Desarrollador Backend»
    if familia_cv is not None:
        return False  # dos roles reconocidos y distintos: «Data Engineer» no es «Data Architect»
    # Un título que el reconocedor no ubica: equivale si sus palabras distintivas ya están en el puesto
    # («Especialista BI» frente a «Data Analyst / BI Analyst»)
    distintivas = set(normal_cv.split()) - _PALABRAS_CARGO
    return bool(distintivas) and distintivas <= set(normal_puesto.split())


class _Catalogo:
    """Skills del catálogo por nombre y sinónimos, para reconocer en el CV lo que ya está en la ficha."""

    def __init__(self, db: Session):
        self.categoria: Dict[str, Optional[str]] = {}
        self.alias: Dict[str, str] = {}  # texto normalizado -> nombre del catálogo
        for nombre, categoria, sinonimos in db.query(
            RecruitingSkill.nombre, RecruitingSkill.categoria, RecruitingSkill.sinonimos
        ).filter(RecruitingSkill.activo.is_(True)):
            self.categoria[nombre] = _texto(categoria)
            for alias in [nombre, *(sinonimos if isinstance(sinonimos, list) else [])]:
                if isinstance(alias, str) and _normal(alias):
                    self.alias.setdefault(_normal(alias), nombre)
        self.habilidades: Set[str] = set()
        for nombre, sinonimos in db.query(RecruitingHabilidad.nombre, RecruitingHabilidad.sinonimos).filter(
            RecruitingHabilidad.activo.is_(True)
        ):
            for alias in [nombre, *(sinonimos if isinstance(sinonimos, list) else [])]:
                if isinstance(alias, str) and _normal(alias):
                    self.habilidades.add(_normal(alias))

    def skills_en(self, item: str) -> List[str]:
        """Las skills del catálogo que nombra el ítem: exacto, o contenidas por palabras (alias de 3+ letras)."""
        texto = _normal(item)
        if texto in self.alias:
            return [self.alias[texto]]
        encontradas: List[str] = []
        for alias, nombre in self.alias.items():
            if len(alias) >= 3 and _contiene(texto, alias) and nombre not in encontradas:
                encontradas.append(nombre)
        return encontradas


class CurriculumService:
    # ------------------------------------------------------------------------------------------ CV adjunto

    @staticmethod
    def _texto_cv(candidato: Candidato) -> Optional[str]:
        """El texto del CV adjunto, o None si no hay o no se pudo leer (la currícula sigue con la ficha)."""
        if not candidato.cv_url:
            return None
        from backend.core.storage import cloud_storage

        try:
            contenido = cloud_storage.download(candidato.cv_url)
        except Exception:
            logger.warning("Currícula: no se pudo descargar el CV del candidato %s", candidato.id, exc_info=True)
            return None
        clave = hashlib.sha256(contenido).hexdigest()
        with _CACHE_CANDADO:
            if clave in _CACHE_TEXTO:
                _CACHE_TEXTO.move_to_end(clave)
                return _CACHE_TEXTO[clave]
        extension = os.path.splitext(candidato.cv_url)[1].lower()
        try:
            texto = CandidatoService._extraer_texto_de_archivo(contenido, extension)
        except Exception:
            logger.warning("Currícula: no se pudo leer el CV del candidato %s", candidato.id, exc_info=True)
            return None
        with _CACHE_CANDADO:
            _CACHE_TEXTO[clave] = texto
            while len(_CACHE_TEXTO) > _CACHE_MAXIMO:
                _CACHE_TEXTO.popitem(last=False)
        return texto

    # ------------------------------------------------------------------------------------------ combinación

    @staticmethod
    def _ubicacion(db: Session, candidato: Candidato) -> Optional[str]:
        """«Ciudad, Provincia» del catálogo; si no está cargado, el texto libre de la ficha. Sin valores de relleno."""
        ciudad = db.get(Ciudad, candidato.ciudad_id) if candidato.ciudad_id else None
        provincia = db.get(Provincia, candidato.provincia_id) if candidato.provincia_id else None
        candidatos = (ciudad.nombre if ciudad else None, provincia.nombre if provincia else None)
        nombres = [n for n in candidatos if not _es_relleno(n)]
        if nombres:
            return ", ".join(nombres)
        return None if _es_relleno(candidato.ubicacion) else _texto(candidato.ubicacion)

    @staticmethod
    def _perfil(candidato: Candidato, cv: Optional[CvAnalizado]) -> List[str]:
        """El puesto de la ficha como título principal; el título del CV solo como complemento, cuando dice algo
        distinto (no una traducción, un sinónimo ni un título más genérico); después el seniority."""
        lineas: List[str] = []
        headline = _texto(candidato.headline)
        puesto = headline if headline and not _es_relleno(headline) else None
        titulo_cv = cv.titulo if cv else None
        if puesto:
            lineas.append(puesto)
        if titulo_cv and not (puesto and _titulo_equivalente(titulo_cv, puesto)):
            lineas.append(titulo_cv)
        seniority = _texto(candidato.seniority)
        if seniority and not _es_relleno(seniority):
            lineas.append(f"Seniority: {seniority}")
        return lineas

    @staticmethod
    def _conocimientos(
        catalogo: _Catalogo, skills_ficha: List[str], habilidades_ficha: List[str], cv: Optional[CvAnalizado]
    ) -> Tuple[List[Tuple[Optional[str], List[str]]], List[str]]:
        """(tecnologías agrupadas, habilidades). Primero la ficha; del CV solo lo que no repite."""
        grupos: "OrderedDict[Optional[str], List[str]]" = OrderedDict()
        presentes: Set[str] = set()  # skills del catálogo ya mostradas
        textos: Set[str] = set()  # textos normalizados ya mostrados

        def agregar_tecnologia(grupo: Optional[str], item: str) -> None:
            grupos.setdefault(grupo, []).append(item)
            textos.add(_normal(item))

        for skill in skills_ficha:
            nombre = catalogo.alias.get(_normal(skill))
            agregar_tecnologia(catalogo.categoria.get(nombre) if nombre else None, skill)
            presentes.update(catalogo.skills_en(skill) or [])

        habilidades = list(habilidades_ficha)
        normal_habilidades = {_normal(h) for h in habilidades}

        def es_repetida(item: str) -> bool:
            normal = _normal(item)
            if not normal or normal in textos:
                return True
            # Contenida en una ya mostrada o que la contiene («Microsoft Power BI» / «Power BI»)
            return any(len(t) >= 3 and (_contiene(normal, t) or _contiene(t, normal)) for t in textos)

        def tecnologia_del_cv(item: str) -> None:
            # Los grupos son siempre las categorías del catálogo; lo que no tiene categoría va a «Otras tecnologías»
            # (los rótulos propios del CV, «Lenguajes» o «Herramientas», duplicarían grupos como «Desarrollo»)
            skills = catalogo.skills_en(item)
            if skills and all(s in presentes for s in skills) or es_repetida(item):
                return
            presentes.update(skills)
            agregar_tecnologia(catalogo.categoria.get(skills[0]) if skills else None, item)

        if cv:
            for rotulo, item in cv.tecnologias:
                palabras = set(_normal(item).split())
                if not rotulo and palabras and palabras <= _PALABRAS_ROTULO and not catalogo.skills_en(item):
                    continue  # «Programming languages» escrito como un ítem más: es un rótulo, no una tecnología
                tecnologia_del_cv(item)
            for item in cv.habilidades:
                if _normal(item) not in normal_habilidades:
                    habilidades.append(item)
                    normal_habilidades.add(_normal(item))
            for item in cv.habilidades_sin_aclarar:
                # «HABILIDADES» de un CV mezcla blandas y técnicas: el catálogo decide; si no, las palabras típicas
                normal = _normal(item)
                if catalogo.skills_en(item):
                    tecnologia_del_cv(item)
                elif normal in catalogo.habilidades or any(p in normal for p in _PALABRAS_BLANDAS):
                    if normal not in normal_habilidades:
                        habilidades.append(item)
                        normal_habilidades.add(normal)
                else:
                    tecnologia_del_cv(item)

        sin_grupo = grupos.pop(None, None)
        # Mismo orden de categorías en todas las currículas (como la referencia: desarrollo primero, bases de datos
        # después); las que no están en la lista van luego, por nombre, y «Otras tecnologías» siempre al final
        orden = {_normal(c): k for k, c in enumerate(_ORDEN_CATEGORIAS)}
        claves = sorted(grupos, key=lambda g: (orden.get(_normal(g), len(orden)), _normal(g)))
        resultado: List[Tuple[Optional[str], List[str]]] = [(g, grupos[g]) for g in claves if grupos[g]]
        if sin_grupo:
            resultado.append((GRUPO_SIN_CATEGORIA if resultado else None, sin_grupo))
        return resultado, habilidades

    @staticmethod
    def datos(db: Session, candidato: Candidato, texto_cv: Optional[str] = None) -> DatosCurriculum:
        nombre = " ".join(p for p in (_texto(candidato.nombre), _texto(candidato.apellido)) if p)
        cv = analizar_cv(texto_cv, nombre) if texto_cv and texto_cv.strip() else None
        linkedin = re.sub(r"^https?://(www\.)?", "", (candidato.linkedin_url or "").strip(), flags=re.I)
        tecnologias, habilidades = CurriculumService._conocimientos(
            _Catalogo(db), _sin_repetidos(candidato.skills), _sin_repetidos(candidato.habilidades), cv
        )
        return DatosCurriculum(
            nombre_completo=nombre,
            email=_texto(candidato.email),
            telefono=_texto(candidato.telefono),
            ubicacion=CurriculumService._ubicacion(db, candidato),
            linkedin=None if _es_relleno(linkedin) else _texto(linkedin),
            perfil=CurriculumService._perfil(candidato, cv),
            resumen=cv.resumen if cv else [],
            experiencias=cv.experiencias if cv else [],
            proyectos=cv.proyectos if cv else [],
            formacion=cv.formacion if cv else [],
            tecnologias=tecnologias,
            habilidades=habilidades,
            complementaria=cv.complementaria if cv else [],
            idiomas=cv.idiomas if cv else [],
        )

    @staticmethod
    def nombre_archivo(candidato: Candidato) -> str:
        """«curricular_Nombre_Apellido.pdf»: espacios como guiones bajos y sin los caracteres que un sistema de archivos
        no admite."""
        nombre = " ".join(p for p in (_texto(candidato.nombre), _texto(candidato.apellido)) if p)
        nombre = re.sub(r'[\\/:*?"<>|;%\x00-\x1f]', "", nombre)
        nombre = re.sub(r"\s+", "_", nombre.strip()).strip("_.")
        return f"curricular_{nombre or 'Candidato'}.pdf"

    @staticmethod
    def generar(
        db: Session, empresa_id: uuid.UUID, candidato_id: str, current_user: Optional[Usuario] = None
    ) -> Tuple[str, bytes]:
        """(nombre del archivo, PDF) de la currícula del candidato. 404/403 como la ficha; 500 si falla el armado."""
        candidato = CandidatoService.get_ficha(db, empresa_id, candidato_id, current_user=current_user)
        texto_cv = CurriculumService._texto_cv(candidato)
        try:
            datos = CurriculumService.datos(db, candidato, texto_cv)
        except Exception:
            # Un CV con una forma que el analizador no contempla no deja al candidato sin currícula
            logger.warning("Currícula: no se pudo analizar el CV del candidato %s", candidato.id, exc_info=True)
            datos = None
        try:
            if datos is None:
                datos = CurriculumService.datos(db, candidato, None)
            return CurriculumService.nombre_archivo(candidato), generar_pdf(datos)
        except Exception:
            logger.error("Error al generar la currícula del candidato %s", candidato.id, exc_info=True)
            raise HTTPException(status_code=500, detail=MENSAJE_ERROR_CURRICULUM)


def nombre_ascii(nombre: str) -> str:
    """El nombre de archivo en ASCII, para el `filename=` de respaldo de Content-Disposition."""
    return unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode("ascii") or "curriculum.pdf"
