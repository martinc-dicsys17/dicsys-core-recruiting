import { readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'

import type { Page, TestInfo } from '@playwright/test'

import { crearDocx, crearPdf } from './archivos'
import { SALIDA, expect } from './fixtures'
import { abrirGrilla, candidatoEnBase } from './helpers'
import { type PdfAnalizado, analizarPdf, renglon } from './pdf'

/** Helpers de las pruebas de Generar Currícula: subir un CV ficticio, generar la currícula y revisar el diseño. */

// Medidas del diseño (puntos PDF, A4)
export const ALTO_ENCABEZADO = 128
export const ANCHO_LATERAL = 190
export const X_PRINCIPAL = 230
export const X_DERECHA = 562

/** Sube el CV por la carga individual y devuelve el id del candidato creado. */
export async function subirCv(page: Page, archivo: string, lineas: string[], email: string): Promise<string> {
  const docx = archivo.endsWith('.docx')
  const mimeType = docx ? 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' : 'application/pdf'
  await abrirGrilla(page)
  await page.getByTestId('abrir-carga-individual').click()
  await page.getByTestId('cv-individual-input').setInputFiles({ name: archivo, mimeType, buffer: docx ? crearDocx(lineas) : crearPdf(lineas) })
  await page.getByTestId('procesar-cv-individual').click()
  await expect(page.getByText('Candidato creado y CV procesado exitosamente.')).toBeVisible()
  const fila = candidatoEnBase(email, 'id, cv_url is not null')
  expect(fila?.[1]).toBe('t') // el CV quedó adjunto
  return fila![0]!
}

/** Genera la currícula desde la ficha, la analiza y adjunta las imágenes de cada página al informe. */
export async function generar(page: Page, id: string, nombreParaPersona: string, info: TestInfo): Promise<PdfAnalizado> {
  // Los specs indican «Curriculum - Nombre Apellido.pdf»; el archivo descargado es «curricular_Nombre_Apellido.pdf»
  const nombreArchivo = nombreParaPersona.replace(/^Curriculum - /, 'curricular_').replace(/ /g, '_')
  await page.goto(`/recruiting/candidatos/${id}`)
  await expect(page.getByTestId('detalle-nombre')).toBeVisible()
  const descarga = page.waitForEvent('download')
  await page.getByTestId('generar-curriculum').click()
  const archivo = await descarga
  expect(archivo.suggestedFilename()).toBe(nombreArchivo)
  const ruta = path.join(SALIDA, nombreArchivo)
  await archivo.saveAs(ruta)
  const pdf = analizarPdf(readFileSync(ruta))
  pdf.imagenes.forEach((png, i) => {
    const imagen = path.join(SALIDA, `${path.parse(nombreArchivo).name} - pagina ${i + 1}.png`)
    writeFileSync(imagen, Buffer.from(png, 'base64'))
    void info.attach(`página ${i + 1}`, { path: imagen, contentType: 'image/png' })
  })
  return pdf
}

/** Lo que toda currícula comparte con la referencia: hoja, encabezado, columnas y pie. */
export function esperarDisenoBase(pdf: PdfAnalizado, nombre: string) {
  expect(Math.round(pdf.ancho)).toBe(595) // A4
  expect(Math.round(pdf.alto)).toBe(842)
  // Encabezado: nombre en mayúsculas centrado y «CURRICULUM» debajo, dentro de la banda
  const titulo = renglon(pdf, nombre.toUpperCase())
  const curriculum = renglon(pdf, 'CURRICULUM')
  expect(titulo.pagina).toBe(1)
  expect(titulo.y1).toBeLessThan(ALTO_ENCABEZADO)
  expect(Math.abs((titulo.x0 + titulo.x1) / 2 - pdf.ancho / 2)).toBeLessThan(20)
  expect(curriculum.y0).toBeGreaterThan(titulo.y1)
  expect(curriculum.y1).toBeLessThan(ALTO_ENCABEZADO)
  // Degradado: violeta a la izquierda, azul a la derecha
  const [ri, gi, bi] = pdf.colores.encabezadoIzquierda
  const [rd, gd, bd] = pdf.colores.encabezadoDerecha
  expect(ri).toBeGreaterThan(120)
  expect(bi).toBeGreaterThan(160)
  expect(ri).toBeGreaterThan(gi! + 40)
  expect(bd).toBeGreaterThan(rd! + 50)
  expect(rd).toBeLessThan(70)
  expect(gd).toBeLessThan(bd!)
  // Franja de color bajo el encabezado (no blanca ni gris)
  const [rf, gf, bf] = pdf.colores.franja
  expect(Math.max(rf!, gf!, bf!) - Math.min(rf!, gf!, bf!)).toBeGreaterThan(40)
  // Columna lateral gris y principal blanca
  const [rl, gl, bl] = pdf.colores.lateral
  expect(rl).toBe(gl)
  expect(gl).toBe(bl)
  expect(rl).toBeGreaterThan(215)
  expect(rl).toBeLessThan(240)
  expect(pdf.colores.principal).toEqual([255, 255, 255])
  // Contacto en la columna lateral
  expect(renglon(pdf, 'DATOS DE CONTACTO').x1).toBeLessThan(ANCHO_LATERAL)
  // Pie discreto con el nombre y la página, en cada hoja
  for (let p = 1; p <= pdf.paginas; p++) {
    const pie = renglon(pdf, `Currículum · Página ${p} de ${pdf.paginas}`)
    expect(pie.texto).toContain(nombre)
    expect(pie.y0).toBeGreaterThan(pdf.alto - 40)
  }
  // Nunca un mensaje genérico de relleno
  expect(pdf.texto).not.toContain('Sin información')
}

/** Posición absoluta (página y altura) del primer renglón con el texto, para comparar el orden. */
export const posicion = (pdf: PdfAnalizado, texto: string) => {
  const r = renglon(pdf, texto)
  return r.pagina * 10_000 + r.y0
}

/** El puesto que la ficha guardó al cargar el CV ('' si la carga no lo detectó). */
export const puestoDeLaFicha = (email: string) => candidatoEnBase(email, 'id, headline')![1] ?? ''

/** El perfil técnico: el puesto de la ficha como primera línea, debajo del título de la sección. */
export function esperarPuestoPrincipal(pdf: PdfAnalizado, puesto: string) {
  const titulo = renglon(pdf, 'PERFIL TÉCNICO')
  const debajo = pdf.renglones
    .filter((r) => r.pagina === titulo.pagina && r.x0 > X_PRINCIPAL && r.y0 > titulo.y1)
    .sort((a, b) => a.y0 - b.y0)
  expect(debajo[0]?.texto.replace(/^[•\s]+/, '')).toBe(puesto)
}

/** El texto de la currícula entre dos títulos de sección (sin viñetas). */
export function entre(pdf: PdfAnalizado, desde: string, hasta?: string): string {
  const inicio = pdf.texto.indexOf(desde)
  expect(inicio, desde).toBeGreaterThanOrEqual(0)
  const fin = hasta ? pdf.texto.indexOf(hasta, inicio) : pdf.texto.length
  expect(fin, hasta).toBeGreaterThan(inicio)
  return pdf.texto.slice(inicio + desde.length, fin).replace(/•/g, ' ').replace(/\s+/g, ' ').trim()
}

/** Los renglones de la columna lateral cuyo texto (sin viñeta) es exactamente el dado. */
export const enLateral = (pdf: PdfAnalizado, texto: string) =>
  pdf.renglones.filter((r) => r.x1 < ANCHO_LATERAL && r.texto.replace(/^[•\s]+/, '') === texto)
