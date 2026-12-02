import { execFileSync } from 'node:child_process'

import { COMPOSE, RAIZ } from './stack'

/**
 * Lectura de un PDF descargado para comprobar su diseño: se analiza con PyMuPDF dentro del backend E2E (ya lo tiene;
 * sin dependencias nuevas en el frontend). Devuelve los renglones con su posición, colores de muestra de cada zona y
 * una imagen PNG de cada página para el informe.
 */
export interface Renglon {
  pagina: number
  texto: string
  x0: number
  y0: number
  x1: number
  y1: number
}

export interface PdfAnalizado {
  paginas: number
  ancho: number
  alto: number
  renglones: Renglon[]
  /** Texto completo, con renglones unidos por espacios y ligaduras («ﬁ») como letras. */
  texto: string
  /** Colores RGB (0-255) de la página 1 en puntos de referencia del diseño. */
  colores: Record<'encabezadoIzquierda' | 'encabezadoDerecha' | 'franja' | 'lateral' | 'principal', number[]>
  /** PNG (base64) de cada página. */
  imagenes: string[]
}

const SCRIPT = String.raw`
import base64, json, sys, unicodedata
import pymupdf
doc = pymupdf.open("pdf", base64.b64decode(sys.stdin.read()))
n = lambda t: unicodedata.normalize("NFKC", t)
renglones = []
for i, pagina in enumerate(doc):
    for bloque in pagina.get_text("dict")["blocks"]:
        for linea in bloque.get("lines", []):
            texto = n("".join(s["text"] for s in linea["spans"])).strip()
            if texto:
                x0, y0, x1, y1 = linea["bbox"]
                renglones.append({"pagina": i + 1, "texto": texto, "x0": x0, "y0": y0, "x1": x1, "y1": y1})
p = doc[0]
pix = p.get_pixmap(dpi=72)
color = lambda x, y: list(pix.pixel(int(x), int(y)))
print(json.dumps({
    "paginas": len(doc), "ancho": p.rect.width, "alto": p.rect.height, "renglones": renglones,
    "texto": " ".join(n(" ".join(pg.get_text() for pg in doc)).split()),
    "colores": {
        "encabezadoIzquierda": color(8, 20), "encabezadoDerecha": color(p.rect.width - 8, 20),
        "franja": color(p.rect.width / 2, 131), "lateral": color(95, p.rect.height - 70),
        "principal": color(400, p.rect.height - 70),
    },
    "imagenes": [base64.b64encode(pg.get_pixmap(dpi=80).tobytes("png")).decode() for pg in doc],
}))
`

export function analizarPdf(contenido: Buffer): PdfAnalizado {
  const salida = execFileSync('docker', [...COMPOSE, 'exec', '-T', 'e2e-backend', 'python', '-c', SCRIPT], {
    cwd: RAIZ,
    encoding: 'utf8',
    input: contenido.toString('base64'),
    maxBuffer: 64 * 1024 * 1024,
    timeout: 120_000,
    stdio: ['pipe', 'pipe', 'pipe'],
  })
  // La última línea es el JSON (antes puede haber avisos de las librerías)
  return JSON.parse(salida.trim().split('\n').at(-1)!) as PdfAnalizado
}

/** Los renglones que contienen el texto (en cualquier página). */
export const renglonesCon = (pdf: PdfAnalizado, texto: string) => pdf.renglones.filter((r) => r.texto.includes(texto))

/** El primer renglón que contiene el texto; falla si no está. */
export function renglon(pdf: PdfAnalizado, texto: string): Renglon {
  const encontrado = renglonesCon(pdf, texto)[0]
  if (!encontrado) throw new Error(`No está «${texto}» en el PDF`)
  return encontrado
}
