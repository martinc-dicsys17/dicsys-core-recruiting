"""Currícula en PDF de un candidato (Recruiting).

Dibuja la ficha con PyMuPDF (ya es dependencia del backend: miniaturas y OCR de CV), con la estructura de la ficha
curricular de referencia: encabezado con degradado violeta y azul, nombre y «CURRICULUM»; columna izquierda gris
(contacto, conocimientos técnicos, habilidades, formación complementaria e idiomas) y columna principal blanca (perfil
técnico, experiencia laboral con línea de tiempo, proyectos y formación profesional), con pie de página.

El texto fluye con `pymupdf.Story` (HTML + CSS) en las dos columnas, cada una por su lado, así el documento crece en
páginas según lo que haya. Lo que la Story no resuelve bien (el período alineado a la derecha del renglón de la empresa,
la línea de tiempo y sus íconos) se dibuja después, con las posiciones reales que informa la Story.

Solo dibuja lo que recibe: no conoce la base ni el CV. Qué datos entran lo decide `curriculum_services.py`.
"""

import re
from dataclasses import dataclass, field
from html import escape
from io import BytesIO
from typing import Dict, List, Optional, Tuple

import pymupdf
from PIL import Image

# A4 vertical, en puntos
ANCHO, ALTO = 595.0, 842.0
ALTO_ENCABEZADO = 128.0
ALTO_FRANJA = 7.0
TOPE = ALTO_ENCABEZADO + ALTO_FRANJA  # donde empieza el cuerpo
TOPE_TEXTO = TOPE + 26
ANCHO_LATERAL = 190.0
X_LATERAL = 26.0  # inicio del texto de la columna lateral
ANCHO_TEXTO_LATERAL = ANCHO_LATERAL - 18 - X_LATERAL
MARGEN_INFERIOR = 48.0
X_LINEA = 214.0  # eje de la línea de tiempo
X_TEXTO = 236.0  # inicio del texto de la columna principal
X_DERECHA = 562.0

AZUL = (0.0, 0.2, 0.6)  # #0033a0: separadores, línea de tiempo e íconos
GRIS_LATERAL = (0.894, 0.894, 0.894)
GRIS_TEXTO = (0.27, 0.27, 0.27)
GRIS_PIE = (0.6, 0.6, 0.6)
VIOLETA_INICIO = (155, 77, 202)
AZUL_FIN = (26, 74, 138)
TAMANO_PERIODO = 9.0
TAMANO_DATO, TAMANO_DATO_MINIMO = 9.0, 7.5  # datos de contacto (`.dato`)

CSS = """
body { font-family: sans-serif; color: #444444; font-size: 9.5pt; }
h2 { font-size: 13.5pt; font-weight: bold; color: #2f3747; margin: 0 0 8pt 0;
     border-bottom: 1.5pt solid #0033a0; padding-bottom: 3pt; }
h3 { font-size: 11pt; font-weight: bold; color: #2f3747; margin: 0 0 5pt 0;
     border-bottom: 1.2pt solid #0033a0; padding-bottom: 3pt; }
p { margin: 0 0 3pt 0; }
ul { margin: 0 0 6pt 0; padding: 0 0 0 11pt; }
li { margin: 0 0 2.5pt 0; }
.seccion { margin-top: 16pt; }
.seccion-lateral { margin-top: 14pt; }
.perfil li { font-size: 10.5pt; color: #333333; }
.resumen { margin: 4pt 0 4pt 0; text-align: justify; }
.empresa { font-size: 10.5pt; font-weight: bold; color: #2f3747; margin: 12pt 0 1pt 0; }
.puesto { font-size: 11pt; color: #333333; margin: 0 0 3pt 0; }
.detalle { font-size: 8.5pt; color: #777777; margin: 0 0 3pt 0; }
.intro { margin: 3pt 0 2pt 0; }
.tareas { margin-top: 3pt; }
.institucion { font-size: 10.5pt; font-weight: bold; color: #2f3747; margin: 10pt 0 1pt 0; }
.titulo-edu { font-size: 10.5pt; color: #333333; margin: 0 0 2pt 0; }
.etiqueta { font-size: 8pt; color: #777777; margin: 6pt 0 0 0; }
.dato { font-size: 9pt; margin: 0 0 2pt 0; }
.grupo { color: #666666; font-size: 9pt; margin: 7pt 0 2pt 0; }
.lista-linea { margin: 0 0 4pt 0; }
"""


@dataclass
class Experiencia:
    """Una experiencia laboral tal como figura en el CV (lo vacío no se dibuja)."""

    empresa: Optional[str]
    puesto: Optional[str]
    periodo: Optional[str]
    detalle: List[str] = field(default_factory=list)  # lo demás del encabezado: ubicación, modalidad
    tareas: List[str] = field(default_factory=list)
    inicio: Optional[Tuple[int, int]] = None  # (año, mes), para ordenar
    fin: Optional[Tuple[int, int]] = None


@dataclass
class Formacion:
    """Un estudio: institución (o el primer renglón del CV), el resto de sus renglones y el período."""

    institucion: Optional[str]
    detalle: List[str] = field(default_factory=list)
    periodo: Optional[str] = None


@dataclass
class DatosCurriculum:
    """Lo que lleva la currícula; todo opcional salvo el nombre. Lo vacío no se dibuja."""

    nombre_completo: str
    email: Optional[str] = None
    telefono: Optional[str] = None
    ubicacion: Optional[str] = None
    linkedin: Optional[str] = None
    perfil: List[str] = field(default_factory=list)  # renglones del perfil técnico (puesto, seniority)
    resumen: List[str] = field(default_factory=list)  # párrafos de presentación
    experiencias: List[Experiencia] = field(default_factory=list)
    proyectos: List[Experiencia] = field(default_factory=list)
    formacion: List[Formacion] = field(default_factory=list)
    # (nombre del grupo o None, tecnologías); None = sin categoría
    tecnologias: List[Tuple[Optional[str], List[str]]] = field(default_factory=list)
    habilidades: List[str] = field(default_factory=list)
    complementaria: List[str] = field(default_factory=list)
    idiomas: List[str] = field(default_factory=list)


def _e(texto: str) -> str:
    return escape(" ".join(texto.split()), quote=False)


def _lista(items: List[str], clase: str = "") -> str:
    atributo = f' class="{clase}"' if clase else ""
    return f"<ul{atributo}>" + "".join(f"<li>{_e(i)}</li>" for i in items) + "</ul>"


def _ancho_periodo(texto: str) -> float:
    return pymupdf.get_text_length(texto, fontname="helv", fontsize=TAMANO_PERIODO) + 10


def _dato_contacto(valor: str) -> str:
    """Un dato de contacto que entra en la columna lateral. La Story no corta palabras sin espacios (un email o un
    LinkedIn largos se recortaban): primero se achica la letra y, si aun así no entra, se parte en renglones antes
    de la «@» o después de «.», «/», «-» o «_», sin perder ningún carácter."""
    texto = " ".join(valor.split())
    # La Story deja ~10pt de sangría a la izquierda y su fuente es apenas más ancha que helv: margen de seguridad
    disponible = (ANCHO_TEXTO_LATERAL - 10) * 0.95

    def ancho(t: str, tamano: float) -> float:
        return max(pymupdf.get_text_length(p, fontname="helv", fontsize=tamano) for p in t.split(" "))

    if ancho(texto, TAMANO_DATO) <= disponible:
        return f'<p class="dato">{_e(texto)}</p>'
    tamano = max(TAMANO_DATO_MINIMO, TAMANO_DATO * disponible / ancho(texto, TAMANO_DATO))
    if ancho(texto, tamano) > disponible:
        renglones: List[str] = []
        for pieza in re.split(r"(?=@)|(?<=[./_-])", texto):
            if renglones and ancho(renglones[-1] + pieza, tamano) <= disponible:
                renglones[-1] += pieza
                continue
            while pieza and ancho(pieza, tamano) > disponible:  # un tramo sin separadores: se corta donde llega
                corte = max(k for k in range(1, len(pieza) + 1) if ancho(pieza[:k], tamano) <= disponible or k == 1)
                renglones.append(pieza[:corte])
                pieza = pieza[corte:]
            if pieza:
                renglones.append(pieza)
        cuerpo = "<br>".join(_e(r) for r in renglones)
    else:
        cuerpo = _e(texto)
    return f'<p class="dato" style="font-size:{tamano:.1f}pt">{cuerpo}</p>'


# ------------------------------------------------------------------------------------------------- columnas


def _hay_principal(d: DatosCurriculum) -> bool:
    return bool(d.perfil or d.resumen or d.experiencias or d.proyectos or d.formacion)


def _html_tecnologias(d: DatosCurriculum, compacto: bool) -> str:
    partes = []
    for grupo, items in d.tecnologias:
        if grupo:
            partes.append(f'<p class="grupo">{_e(grupo)}</p>')
        if compacto:
            partes.append(f'<p class="lista-linea">{" · ".join(_e(t) for t in items)}</p>')
        else:
            partes.append(_lista(items))
    return "".join(partes)


def _lateral_html(d: DatosCurriculum, conocimientos: bool) -> str:
    """Columna gris. Sin contenido para la principal, los conocimientos y habilidades pasan a la principal."""
    partes: List[str] = []

    def seccion(titulo: str, cuerpo: str) -> None:
        clase = ' class="seccion-lateral"' if partes else ""
        partes.append(f"<h3{clase}>{titulo}</h3>{cuerpo}")

    contacto = [("Email", d.email), ("Teléfono", d.telefono), ("Ubicación", d.ubicacion), ("LinkedIn", d.linkedin)]
    contacto = [(etiqueta, valor) for etiqueta, valor in contacto if valor and valor.strip()]
    if contacto:
        seccion(
            "DATOS DE CONTACTO",
            "".join(f'<p class="etiqueta">{etiqueta}</p>{_dato_contacto(valor)}' for etiqueta, valor in contacto),
        )
    if conocimientos and d.tecnologias:
        seccion("CONOCIMIENTOS TÉCNICOS", _html_tecnologias(d, compacto=False))
    if conocimientos and d.habilidades:
        seccion("HABILIDADES", _lista(d.habilidades))
    if d.complementaria:
        seccion("FORMACIÓN COMPLEMENTARIA", _lista(d.complementaria))
    if d.idiomas:
        seccion("IDIOMAS", _lista(d.idiomas))
    return "".join(partes)


def _principal_html(d: DatosCurriculum) -> str:
    """Columna principal. Los ids marcan dónde van los íconos (s-*), los puntos de la línea de tiempo (e-*) y los
    períodos alineados a la derecha (e-* y f-*)."""
    partes: List[str] = []

    def titulo(identificador: str, texto: str) -> None:
        clase = ' class="seccion"' if partes else ""
        partes.append(f'<h2 id="{identificador}"{clase}>{texto}</h2>')

    if d.perfil or d.resumen:
        titulo("s-perfil", "PERFIL TÉCNICO")
        if d.perfil:
            partes.append(_lista(d.perfil, "perfil"))
        partes.extend(f'<p class="resumen">{_e(p)}</p>' for p in d.resumen)
    def entradas(lista: List[Experiencia], prefijo: str) -> None:
        for k, exp in enumerate(lista):
            encabezado = exp.empresa or exp.puesto
            reserva = f' style="margin-right:{_ancho_periodo(exp.periodo):.0f}pt"' if exp.periodo else ""
            if encabezado:
                texto = exp.empresa.upper() if exp.empresa and len(exp.empresa) <= 45 else encabezado
                partes.append(f'<p id="{prefijo}-{k}" class="empresa"{reserva}>{_e(texto)}</p>')
                if exp.empresa and exp.puesto:
                    partes.append(f'<p class="puesto">{_e(exp.puesto)}</p>')
            elif exp.periodo:
                partes.append(f'<p id="{prefijo}-{k}" class="empresa"{reserva}>&#160;</p>')
            if exp.detalle:
                partes.append(f'<p class="detalle">{" · ".join(_e(x) for x in exp.detalle)}</p>')
            # Los rótulos («Logros:», «Cliente: ...») van como texto; las tareas, como viñetas
            vinetas: List[str] = []
            for tarea in exp.tareas:
                if tarea.rstrip().endswith(":") or tarea.lower().startswith(("cliente", "clientes", "proyecto:")):
                    if vinetas:
                        partes.append(_lista(vinetas, "tareas"))
                        vinetas = []
                    partes.append(f'<p class="intro">{_e(tarea)}</p>')
                else:
                    vinetas.append(tarea)
            if vinetas:
                partes.append(_lista(vinetas, "tareas"))

    if d.experiencias:
        titulo("s-experiencia", "EXPERIENCIA LABORAL")
        entradas(d.experiencias, "e")
    if d.proyectos:
        titulo("s-proyectos", "PROYECTOS")
        entradas(d.proyectos, "p")
    if d.formacion:
        titulo("s-formacion", "FORMACIÓN PROFESIONAL")
        for k, f in enumerate(d.formacion):
            reserva = f' style="margin-right:{_ancho_periodo(f.periodo):.0f}pt"' if f.periodo else ""
            principal = _e(f.institucion) if f.institucion else "&#160;"
            partes.append(f'<p id="f-{k}" class="institucion"{reserva}>{principal}</p>')
            partes.extend(f'<p class="titulo-edu">{_e(x)}</p>' for x in f.detalle)
    if not _hay_principal(d):
        # Sin perfil, experiencia ni formación: los conocimientos ocupan la columna principal (no queda vacía)
        if d.tecnologias:
            titulo("s-conocimientos", "CONOCIMIENTOS TÉCNICOS")
            partes.append(_html_tecnologias(d, compacto=True))
        if d.habilidades:
            titulo("s-habilidades", "HABILIDADES")
            partes.append(f'<p class="lista-linea">{" · ".join(_e(h) for h in d.habilidades)}</p>')
    return "".join(partes)


# ---------------------------------------------------------------------------------------------- decoración


def _degradado(ancho_px: int, alto_px: int, tramos: List[Tuple[float, Tuple[int, int, int]]]) -> bytes:
    """PNG con un degradado horizontal por tramos [(posición 0..1, color)], para pegarlo estirado en la página."""
    imagen = Image.new("RGB", (ancho_px, alto_px))
    columna = []
    for x in range(ancho_px):
        t = x / max(ancho_px - 1, 1)
        for (t0, c0), (t1, c1) in zip(tramos, tramos[1:]):
            if t <= t1:
                k = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
                columna.append(tuple(round(a + (b - a) * k) for a, b in zip(c0, c1)))
                break
        else:
            columna.append(tramos[-1][1])
    imagen.putdata([columna[x] for _ in range(alto_px) for x in range(ancho_px)])
    salida = BytesIO()
    imagen.save(salida, format="PNG")
    return salida.getvalue()


def _tamano_nombre(nombre: str) -> float:
    """Tamaño del nombre del encabezado según su largo, para que entre en una o dos líneas."""
    largo = len(nombre)
    if largo <= 22:
        return 28.0
    if largo <= 32:
        return 23.0
    if largo <= 44:
        return 18.0
    return 14.0


def _pagina_encabezado(pagina: "pymupdf.Page", nombre: str, banda: bytes, franja: bytes) -> None:
    pagina.insert_image(pymupdf.Rect(0, 0, ANCHO, ALTO_ENCABEZADO), stream=banda, keep_proportion=False)
    pagina.insert_image(pymupdf.Rect(0, ALTO_ENCABEZADO, ANCHO, TOPE), stream=franja, keep_proportion=False)
    # Filetes finos arriba y abajo del nombre, como en la ficha de referencia
    for y in (34.0, 82.0):
        pagina.draw_line((118, y), (ANCHO - 118, y), color=(1, 1, 1), width=0.6)
    html = (
        f'<p style="text-align:center;color:#ffffff;font-weight:bold;font-size:{_tamano_nombre(nombre)}pt;'
        f'margin:0">{_e(nombre.upper())}</p>'
    )
    pagina.insert_htmlbox(pymupdf.Rect(60, 38, ANCHO - 60, 80), html, css="body{font-family:sans-serif}")
    pagina.insert_htmlbox(
        pymupdf.Rect(60, 88, ANCHO - 60, 112),
        '<p style="text-align:center;color:#ffffff;font-size:13pt;margin:0">CURRICULUM</p>',
        css="body{font-family:sans-serif}",
    )


def _icono(pagina: "pymupdf.Page", c: "pymupdf.Point", tipo: str) -> None:
    """Círculo azul con un pictograma blanco simple según la sección (persona, maletín, birrete, carpeta, punto)."""
    blanco = (1, 1, 1)
    pagina.draw_circle(c, 9.5, color=AZUL, fill=AZUL, width=0)
    if tipo == "s-perfil":
        pagina.draw_circle(pymupdf.Point(c.x, c.y - 2.6), 2.4, color=blanco, fill=blanco, width=0)
        pagina.draw_sector(pymupdf.Point(c.x, c.y + 5.2), pymupdf.Point(c.x - 4.6, c.y + 5.2), 180, color=blanco,
                           fill=blanco, width=0, fullSector=True)
    elif tipo == "s-experiencia":
        pagina.draw_rect(pymupdf.Rect(c.x - 5, c.y - 2.2, c.x + 5, c.y + 4.4), color=blanco, fill=blanco, width=0)
        pagina.draw_rect(pymupdf.Rect(c.x - 2.2, c.y - 4.6, c.x + 2.2, c.y - 2.2), color=blanco, width=0.9)
    elif tipo == "s-formacion":
        pagina.draw_polyline(
            [(c.x - 6, c.y - 1.2), (c.x, c.y - 4.2), (c.x + 6, c.y - 1.2), (c.x, c.y + 1.8), (c.x - 6, c.y - 1.2)],
            color=blanco, fill=blanco, width=0,
        )
        pagina.draw_rect(pymupdf.Rect(c.x - 3.4, c.y + 0.4, c.x + 3.4, c.y + 3.8), color=blanco, fill=blanco, width=0)
    elif tipo == "s-proyectos":
        pagina.draw_rect(pymupdf.Rect(c.x - 5, c.y - 2.6, c.x + 5, c.y + 4), color=blanco, fill=blanco, width=0)
        pagina.draw_rect(pymupdf.Rect(c.x - 5, c.y - 4.2, c.x - 0.8, c.y - 2.2), color=blanco, fill=blanco, width=0)
    else:
        pagina.draw_circle(c, 2.6, color=blanco, fill=blanco, width=0)


def _franjas() -> Tuple[bytes, bytes]:
    banda = _degradado(256, 8, [(0.0, VIOLETA_INICIO), (0.55, AZUL_FIN), (1.0, (22, 62, 120))])
    franja = _degradado(
        256,
        4,
        [
            (0.0, (222, 196, 38)),
            (0.18, (222, 120, 38)),
            (0.34, (96, 150, 70)),
            (0.5, (60, 170, 210)),
            (0.7, (20, 110, 170)),
            (0.88, (60, 70, 150)),
            (1.0, (140, 90, 170)),
        ],
    )
    return banda, franja


def _periodos_por_id(d: DatosCurriculum) -> Dict[str, str]:
    periodos = {f"e-{k}": e.periodo for k, e in enumerate(d.experiencias) if e.periodo}
    periodos.update({f"p-{k}": p.periodo for k, p in enumerate(d.proyectos) if p.periodo})
    periodos.update({f"f-{k}": f.periodo for k, f in enumerate(d.formacion) if f.periodo})
    return periodos


# ----------------------------------------------------------------------------------------------- generación


def generar_pdf(datos: DatosCurriculum) -> bytes:
    """El PDF de la currícula. Lanza la excepción de PyMuPDF si el dibujo falla; el service la traduce."""
    rect_lateral = pymupdf.Rect(X_LATERAL, TOPE_TEXTO, X_LATERAL + ANCHO_TEXTO_LATERAL, ALTO - MARGEN_INFERIOR)
    rect_principal = pymupdf.Rect(X_TEXTO, TOPE_TEXTO, X_DERECHA, ALTO - MARGEN_INFERIOR)

    con_principal = _hay_principal(datos)
    lateral_html = _lateral_html(datos, conocimientos=con_principal)
    principal_html = _principal_html(datos)
    historia_lateral = pymupdf.Story(html=lateral_html, user_css=CSS) if lateral_html else None
    historia_principal = pymupdf.Story(html=principal_html, user_css=CSS) if principal_html else None
    periodos = _periodos_por_id(datos)
    banda, franja = _franjas()

    # 1) el texto de cada página, sin decorar, y dónde quedó cada elemento marcado
    buffer = BytesIO()
    escritor = pymupdf.DocumentWriter(buffer)
    paginas: List[dict] = []
    hay_lateral, hay_principal = historia_lateral is not None, historia_principal is not None
    while hay_lateral or hay_principal or not paginas:
        dispositivo = escritor.begin_page(pymupdf.Rect(0, 0, ANCHO, ALTO))
        info: dict = {"y_fin": None, "marcas": [], "continua": False}
        if hay_lateral:
            hay_lateral, _ = historia_lateral.place(rect_lateral)
            historia_lateral.draw(dispositivo)
        if hay_principal:
            hay_principal, usado = historia_principal.place(rect_principal)
            marcas = info["marcas"]

            def anotar(pos):
                if pos.id and pos.open_close & 1:  # solo al abrir el elemento
                    marcas.append((pos.id, pymupdf.Rect(pos.rect)))

            historia_principal.element_positions(anotar)
            historia_principal.draw(dispositivo)
            info["y_fin"] = usado[3]
            info["continua"] = any(p["y_fin"] is not None for p in paginas)
        escritor.end_page()
        paginas.append(info)
    escritor.close()

    # 2) cada página final: decorado + el texto compuesto encima
    contenido = pymupdf.open("pdf", buffer.getvalue())
    final = pymupdf.open()
    total = len(paginas)
    for numero, info in enumerate(paginas):
        pagina = final.new_page(width=ANCHO, height=ALTO)
        pagina.draw_rect(pymupdf.Rect(0, TOPE, ANCHO_LATERAL, ALTO), color=None, fill=GRIS_LATERAL)
        _pagina_encabezado(pagina, datos.nombre_completo, banda, franja)
        secciones = [(i, r) for i, r in info["marcas"] if i.startswith("s-")]
        if info["y_fin"] is not None and (secciones or info["continua"]):
            # Línea de tiempo: desde el primer título (o el tope, si continúa la página anterior) hasta el contenido
            y0 = secciones[0][1].y0 + 9 if secciones else TOPE_TEXTO - 6
            y1 = max(info["y_fin"], y0 + 20)
            pagina.draw_line((X_LINEA, y0), (X_LINEA, y1), color=AZUL, width=1.0)
        for identificador, rect in info["marcas"]:
            if identificador.startswith("s-"):
                _icono(pagina, pymupdf.Point(X_LINEA, rect.y0 + 9), identificador)
            elif identificador.startswith(("e-", "p-")):
                centro = pymupdf.Point(X_LINEA, rect.y0 + 6)
                pagina.draw_circle(centro, 3.2, color=AZUL, fill=(1, 1, 1), width=1.0)
            if identificador in periodos:
                texto = periodos[identificador]
                ancho = pymupdf.get_text_length(texto, fontname="helv", fontsize=TAMANO_PERIODO)
                pagina.insert_text(
                    (X_DERECHA - ancho, rect.y0 + 9.5), texto, fontname="helv", fontsize=TAMANO_PERIODO,
                    color=GRIS_TEXTO,
                )
        pie = f"{datos.nombre_completo} · Currículum · Página {numero + 1} de {total}"
        ancho_pie = pymupdf.get_text_length(pie, fontname="helv", fontsize=7.5)
        centro_pie = (X_TEXTO + X_DERECHA) / 2
        pagina.insert_text((centro_pie - ancho_pie / 2, ALTO - 20), pie, fontname="helv", fontsize=7.5, color=GRIS_PIE)
        pagina.show_pdf_page(pagina.rect, contenido, numero)
    resultado = final.tobytes(garbage=3, deflate=True)
    contenido.close()
    final.close()
    return resultado
