import path from 'node:path'

import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { estadoDe, expect, SALIDA, test } from '../fixtures'
import { hoyArgentina, personaEnIngreso } from '../incorporaciones'
import { sql } from '../stack'

/**
 * SMOKE de la Prioridad 2 de Recruiting, de punta a punta por el navegador: ciclo de vida de una búsqueda (suspender,
 * reabrir, cancelar), búsqueda de tres vacantes cubierta desde el Pipeline, corrección de la fecha de incorporación y
 * cierre anticipado. Todo lo que cambia datos se hace con clics; la API solo prepara a las personas (alta + asignación) y
 * la base aislada se lee con SELECT para comprobar que lo que muestra la pantalla es lo que quedó guardado.
 *
 * Única escritura directa en la base de pruebas (igual que 23-estados-e-incorporaciones): la fecha de apertura de la
 * búsqueda de tres vacantes se retrasa 30 días. La interfaz no permite editarla y el backend rechaza fechas de
 * incorporación anteriores a la apertura, de modo que sin esto una búsqueda creada hoy no admitiría corrección alguna.
 */
test.use({ storageState: estadoDe('autorizado') })
test.describe.configure({ mode: 'serial' })

const S = Date.now().toString(36)
const CAPTURAS = path.join(SALIDA, 'capturas-smoke-prioridad2')
const USUARIO_EMAIL = 'reclutador.e2e@dicsys.com' // el usuario «autorizado» de la semilla (nombre «Reclutador E2E»)
const USUARIO_NOMBRE = 'Reclutador'

let api: ClienteApi
let secuencia = 0

test.beforeAll(async () => {
  api = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
})

// ---- Helpers ----------------------------------------------------------------------------------------------------

const toast = (page: Page) => page.getByTestId('toast')
const movimientos = (page: Page) => page.getByTestId('movimiento-estado')
const fila = (page: Page, nombre: string) => page.getByTestId('fila-candidato').filter({ hasText: nombre })
const ddmmaaaa = (iso: string) => iso.split('-').reverse().join('/')

/** Lo mismo que formatearFechaHora de la pantalla, sobre un timestamp UTC de la base (la zona es la de este equipo, como la del navegador). */
function fechaHoraPantalla(timestampUtc: string): string {
  const d = new Date(`${timestampUtc.replace(' ', 'T').slice(0, 19)}Z`)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`
}
const sumarDias = (iso: string, dias: number): string => {
  const d = new Date(`${iso}T12:00:00`)
  d.setDate(d.getDate() + dias)
  return d.toLocaleDateString('en-CA')
}
async function capturar(page: Page, nombre: string, completa = false): Promise<void> {
  await page.waitForTimeout(700) // animación de entrada de los modales
  await page.screenshot({ path: path.join(CAPTURAS, nombre), fullPage: completa })
}

/** «+ Búsqueda» → formulario → «Crear Oportunidad» → el listado la muestra → su ficha. Devuelve el id (de la URL de la ficha). */
async function crearBusquedaPorUI(page: Page, titulo: string, vacantes: number): Promise<string> {
  await page.goto('/recruiting/oportunidades')
  await page.getByTestId('nueva-busqueda').click()
  await expect(page).toHaveURL(/\/v2\/recruiting\/oportunidades\/nueva$/)
  await expect(page.locator('#reclutador option')).not.toHaveCount(1)
  await page.locator('#titulo').fill(titulo)
  await page.locator('#cliente').fill('Cliente Smoke P2 E2E')
  await page.locator('#vacantes').fill(String(vacantes))
  await page.getByTestId('guardar').click()
  await expect(page.getByText('Oportunidad creada exitosamente.')).toBeVisible()
  await expect(page).toHaveURL(/\/v2\/recruiting\/oportunidades$/)
  await page.goto(`/recruiting/oportunidades?busqueda=${encodeURIComponent(titulo)}`)
  await expect(page.getByTestId('fila-busqueda')).toHaveCount(1)
  await page.getByTestId('fila-busqueda').getByTestId('enlace-busqueda').click()
  await expect(page.getByTestId('busqueda-titulo')).toHaveText(titulo)
  const id = /\/oportunidades\/([0-9a-f-]{36})/.exec(page.url())?.[1]
  if (!id) throw new Error(`No se pudo leer el id de la búsqueda de ${page.url()}`)
  return id
}

/** Persona nueva asignada a la búsqueda en la etapa inicial (mismo alta y asignación que usan los demás specs). */
async function personaAsignada(busquedaId: string, prefijo: string): Promise<{ id: string; nombre: string }> {
  secuencia += 1
  const apellido = `${prefijo}${S}${secuencia}`
  const c = await api.post<{ id: string }>('/recruiting/candidatos', {
    nombre: 'Persona',
    apellido,
    email: `${prefijo.toLowerCase()}.${apellido.toLowerCase()}@example.com`,
    telefono: '+5493515550177',
    seniority: 'Senior',
  })
  await api.post(`/recruiting/oportunidades/${busquedaId}/candidatos`, { candidato_id: c.id })
  return { id: c.id, nombre: `Persona ${apellido}` }
}

/** Camino más corto permitido del embudo hasta Ingreso (con los saltos Líder → Cliente y Cliente → Examen), todo por el Pipeline. */
async function llevarAIngresoPorPipeline(page: Page, nombre: string): Promise<void> {
  for (const destino of ['Screening', 'Entrevista RRHH', 'Entrevista Líder Dicsys', 'Entrevista Cliente', 'Examen Médico Preocupacional', 'Ingreso']) {
    await fila(page, nombre).getByTestId('mover-etapa').click()
    const modal = page.getByTestId('modal-mover')
    await modal.getByTestId('nueva-etapa').selectOption(destino)
    if (destino === 'Entrevista Líder Dicsys') await modal.locator('#pretensionSalarialInput').pressSequentially('1500000')
    await modal.getByTestId('confirmar-avance').click()
    await expect(modal).toHaveCount(0)
    await expect(fila(page, nombre).getByTestId('etapa-actual')).toHaveText(destino)
  }
  await expect(fila(page, nombre).getByTestId('incorporacion-badge')).toHaveText('Ingreso: incorporación pendiente')
}

async function abrirPipeline(page: Page, id: string, titulo: string): Promise<void> {
  await page.goto(`/recruiting/oportunidades/${id}/pipeline`)
  await expect(page.getByTestId('pipeline-titulo')).toHaveText(titulo)
}

/** Suspender o cancelar desde la ficha: Editar → estado → Guardar → motivo (categoría + descripción) → Confirmar. */
async function cambiarEstadoConMotivo(page: Page, destino: string, categoria: string, descripcion: string, captura: string): Promise<void> {
  await page.getByTestId('editar').click()
  await page.getByTestId('estado-editar').selectOption(destino)
  await page.getByTestId('guardar-cambios').click()
  const modal = page.getByTestId('modal-motivo-estado')
  await modal.getByTestId('motivo-categoria').selectOption(categoria)
  await modal.getByTestId('motivo-descripcion').fill(descripcion)
  await capturar(page, captura)
  await modal.getByTestId('motivo-confirmar').click()
  await expect(toast(page)).toHaveText('Búsqueda actualizada correctamente.')
}

// SELECT de solo lectura sobre la base aislada
const historialEstados = (id: string) =>
  sql(
    `select coalesce(h.estado_anterior,''), h.estado_nuevo, coalesce(h.motivo_categoria,''), coalesce(h.motivo_descripcion,''), coalesce(u.email,''), h.fecha_cambio from recruiting_historial_estados_busqueda h left join core_usuarios u on u.id=h.usuario_id where h.oportunidad_id='${id}' order by h.fecha_cambio, h.created_at`,
  )
const historialIncorporaciones = (id: string) =>
  sql(
    `select coalesce(hi.fecha_anterior::text,''), hi.fecha_nueva::text, coalesce(hi.motivo,''), coalesce(u.email,''), hi.gestion_id, g.candidato_id from recruiting_historial_incorporaciones hi join "recruiting_gestionBusqueda" g on g.id=hi.gestion_id left join core_usuarios u on u.id=hi.usuario_id where g.oportunidad_id='${id}' order by hi.fecha_modificacion, hi.id`,
  )
const postulaciones = (id: string) =>
  sql(
    `select candidato_id, etapa_actual, coalesce(fecha_incorporacion::text,''), (ingreso_confirmado_por_id is not null)::text, (fecha_incorporacion_actualizada_por_id is not null)::text, id from "recruiting_gestionBusqueda" where oportunidad_id='${id}' order by created_at, id`,
  )
const oportunidad = (id: string) => sql(`select estado, vacantes::text from recruiting_oportunidades where id='${id}'`)[0]!

// ---- Prueba 1 ---------------------------------------------------------------------------------------------------

test('1. ciclo de vida: crear, suspender, reabrir y cancelar, con historial, motivos, fechas y usuario', async ({ page }) => {
  const titulo = `Smoke P2 Ciclo ${S}`
  const id = await crearBusquedaPorUI(page, titulo, 1)

  // Alta registrada
  await expect(movimientos(page)).toHaveCount(1)
  await expect(movimientos(page).first()).toContainText('Alta de la búsqueda')
  await expect(movimientos(page).first()).toContainText(USUARIO_NOMBRE)

  // Suspender con motivo + descripción
  await cambiarEstadoConMotivo(page, 'Suspendida', 'cambio_prioridades', 'Se posterga por cambio de foco', 'p1-modal-suspender.png')
  await expect(movimientos(page)).toHaveCount(2)
  const susp = movimientos(page).nth(1)
  await expect(susp).toContainText('Abierta')
  await expect(susp).toContainText('Suspendida')
  await expect(susp).toContainText('Cambio de prioridades del negocio')
  await expect(susp).toContainText('Se posterga por cambio de foco')
  await expect(susp).toContainText(USUARIO_NOMBRE)
  await capturar(page, 'p1-historial-suspendida.png', true)

  // Reabrir
  await page.getByTestId('editar').click()
  await page.getByTestId('estado-editar').selectOption('Abierta')
  await page.getByTestId('guardar-cambios').click()
  await expect(toast(page)).toHaveText('Búsqueda actualizada correctamente.')
  await expect(movimientos(page)).toHaveCount(3)
  await expect(movimientos(page).nth(2)).toContainText('Reapertura')
  // el historial conserva ambos movimientos (suspensión y reapertura) con su motivo original
  await expect(movimientos(page).nth(1)).toContainText('Se posterga por cambio de foco')

  // Cancelar con otro motivo
  await cambiarEstadoConMotivo(page, 'Cancelada', 'presupuesto', 'Sin presupuesto aprobado', 'p1-modal-cancelar.png')
  await expect(movimientos(page)).toHaveCount(4)
  const canc = movimientos(page).nth(3)
  await expect(canc).toContainText('Abierta')
  await expect(canc).toContainText('Cancelada')
  await expect(canc).toContainText('Presupuesto')
  await expect(canc).toContainText('Sin presupuesto aprobado')
  await expect(canc).toContainText(USUARIO_NOMBRE)
  await capturar(page, 'p1-historial-final.png', true)

  // Recargar: lo mostrado sale de lo guardado
  await page.reload()
  await expect(movimientos(page)).toHaveCount(4)

  // PostgreSQL = pantalla
  const filas = historialEstados(id)
  expect(filas.map((f) => f.slice(0, 5))).toEqual([
    ['', 'Abierta', '', '', USUARIO_EMAIL],
    ['Abierta', 'Suspendida', 'cambio_prioridades', 'Se posterga por cambio de foco', USUARIO_EMAIL],
    ['Suspendida', 'Abierta', '', '', USUARIO_EMAIL],
    ['Abierta', 'Cancelada', 'presupuesto', 'Sin presupuesto aprobado', USUARIO_EMAIL],
  ])
  for (const [i, f] of filas.entries()) await expect(movimientos(page).nth(i)).toContainText(fechaHoraPantalla(f[5]!))
  expect(oportunidad(id)).toEqual(['Cancelada', '1'])
})

// ---- Pruebas 2 y 3 (comparten la búsqueda de tres vacantes) ----------------------------------------------------------

const tres = { id: '', titulo: `Smoke P2 Tres Vacantes ${S}`, personas: [] as { id: string; nombre: string }[], fecha: hoyArgentina() }

test('2. tres vacantes: cada incorporación se confirma desde el Pipeline y la tercera cierra la búsqueda como Ganada', async ({ page }) => {
  test.setTimeout(240_000)
  tres.id = await crearBusquedaPorUI(page, tres.titulo, 3)
  sql(`update recruiting_oportunidades set fecha_creacion = current_date - 30 where id='${tres.id}'`) // ver nota del encabezado
  for (let i = 0; i < 3; i++) tres.personas.push(await personaAsignada(tres.id, 'Tres'))

  await abrirPipeline(page, tres.id, tres.titulo)
  await expect(page.getByTestId('estado-busqueda')).toHaveText('Abierta')
  await expect(page.getByTestId('vacantes-pipeline')).toContainText('cubiertas: 0')

  for (const [i, p] of tres.personas.entries()) {
    const n = i + 1
    await llevarAIngresoPorPipeline(page, p.nombre)
    if (i === 0) await capturar(page, 'p2-primera-en-ingreso.png')

    await fila(page, p.nombre).getByTestId('incorporacion').click()
    const modal = page.getByTestId('modal-incorporacion')
    await expect(modal).toContainText(p.nombre)
    await expect(modal.getByTestId('incorporacion-vacantes')).toContainText(`${i} de 3`)
    await modal.getByTestId('incorporacion-fecha-input').fill(tres.fecha)
    await modal.getByTestId('incorporacion-observacion').fill(`Ingreso real ${n}`)
    await modal.getByTestId('confirmar-incorporacion-guardar').click()
    if (n < 3) await expect(toast(page)).toContainText(`Vacantes cubiertas: ${n} de 3.`)
    else await expect(toast(page)).toContainText('Se cubrieron todas las vacantes (3 de 3): la búsqueda quedó Ganada y cerrada.')
    await expect(modal.getByTestId('incorporacion-estado')).toHaveText('Confirmada')
    await expect(modal.getByTestId('incorporacion-vacantes')).toContainText(`${n} de 3`)
    await modal.getByText('Cerrar', { exact: true }).click()
    await expect(fila(page, p.nombre).getByTestId('incorporacion-badge')).toContainText('Incorporado el')
    await expect(page.getByTestId('vacantes-pipeline')).toContainText(`cubiertas: ${n}`)
    if (n < 3) {
      // con 1 o 2 de 3 la búsqueda sigue abierta
      await expect(page.getByTestId('estado-busqueda')).toHaveText('Abierta')
      expect(oportunidad(tres.id)[0]).toBe('Abierta')
      await capturar(page, `p2-${n}-de-3.png`)
    }
  }

  // Cerrada sola como Ganada, 3 cubiertas y 0 pendientes
  await page.reload()
  await expect(page.getByTestId('aviso-busqueda-ganada')).toContainText('Se cubrieron todas las vacantes (3 de 3)')
  await expect(page.getByTestId('estado-busqueda')).toHaveText('Ganada')
  await expect(page.getByTestId('vacantes-pipeline')).toContainText('pendientes: 0')
  await page.goto(`/recruiting/oportunidades/${tres.id}`)
  await expect(page.getByTestId('vacantes-cubiertas')).toHaveText('3 cubierta(s)')
  await expect(page.getByTestId('vacantes-pendientes')).toHaveText('0 pendiente(s)')
  await expect(movimientos(page).last()).toContainText('Ganada')
  await expect(movimientos(page).last()).toContainText('Cierre automático: se cubrieron todas las vacantes')
  await capturar(page, 'p2-ficha-ganada.png', true)

  // PostgreSQL: una postulación por persona, cada una con su fecha y su propio registro de auditoría
  expect(oportunidad(tres.id)).toEqual(['Ganada', '3'])
  const gestiones = postulaciones(tres.id)
  expect(gestiones).toHaveLength(3)
  expect(gestiones.map((g) => g[0]).sort()).toEqual(tres.personas.map((p) => p.id).sort())
  for (const g of gestiones) expect([g[1], g[2], g[3]]).toEqual(['Ingreso', tres.fecha, 'true'])
  const hist = historialIncorporaciones(tres.id)
  expect(hist).toHaveLength(3)
  expect(new Set(hist.map((h) => h[4])).size).toBe(3) // tres postulaciones distintas
  for (const h of hist) {
    expect(h.slice(0, 4)).toEqual(['', tres.fecha, expect.stringMatching(/^Ingreso real [123]$/), USUARIO_EMAIL])
    expect(gestiones.find((g) => g[5] === h[4])?.[0]).toBe(h[5]) // la fila de auditoría es de SU postulación
  }
  const estados = historialEstados(tres.id)
  expect(estados.map((e) => [e[0], e[1]])).toEqual([['', 'Abierta'], ['Abierta', 'Ganada']])
})

test('3. corrección de la fecha de incorporación: conserva la anterior, el usuario y el motivo, sin duplicar', async ({ page }) => {
  const persona = tres.personas[1]!
  const corregida = sumarDias(tres.fecha, -3)
  await abrirPipeline(page, tres.id, tres.titulo)
  await fila(page, persona.nombre).getByTestId('incorporacion').click()
  const modal = page.getByTestId('modal-incorporacion')
  await expect(modal.getByTestId('incorporacion-estado')).toHaveText('Confirmada')
  await expect(modal.getByTestId('incorporacion-fecha')).toHaveText(ddmmaaaa(tres.fecha))

  await modal.getByTestId('incorporacion-fecha-nueva').fill(corregida)
  await modal.getByTestId('incorporacion-motivo-correccion').fill('Firma de contrato adelantada')
  await modal.getByTestId('corregir-incorporacion').click()
  await expect(toast(page)).toContainText('Se corrigió la fecha de incorporación')

  await expect(modal.getByTestId('incorporacion-fecha')).toHaveText(ddmmaaaa(corregida))
  await expect(modal.getByTestId('incorporacion-corrigio')).toContainText(USUARIO_NOMBRE)
  const items = modal.getByTestId('incorporacion-historial').locator('li')
  await expect(items).toHaveCount(2)
  await expect(items.nth(0)).toContainText(`Confirmada: ${ddmmaaaa(tres.fecha)}`)
  await expect(items.nth(1)).toContainText(`${ddmmaaaa(tres.fecha)} → ${ddmmaaaa(corregida)}`)
  await expect(items.nth(1)).toContainText(USUARIO_NOMBRE)
  await expect(items.nth(1)).toContainText('Motivo: Firma de contrato adelantada')
  await capturar(page, 'p3-historial-incorporacion.png')
  await modal.getByText('Cerrar', { exact: true }).click()

  // PostgreSQL: misma postulación, 4 filas de auditoría en total (3 confirmaciones + 1 corrección), ninguna duplicada
  const gestiones = postulaciones(tres.id)
  expect(gestiones).toHaveLength(3)
  const g = gestiones.find((x) => x[0] === persona.id)!
  expect([g[2], g[3], g[4]]).toEqual([corregida, 'true', 'true'])
  for (const otra of gestiones.filter((x) => x[0] !== persona.id)) expect(otra[2]).toBe(tres.fecha) // las demás no cambian
  const hist = historialIncorporaciones(tres.id)
  expect(hist).toHaveLength(4)
  expect(hist.filter((h) => h[5] === persona.id).map((h) => h.slice(0, 4))).toEqual([
    ['', tres.fecha, 'Ingreso real 2', USUARIO_EMAIL],
    [tres.fecha, corregida, 'Firma de contrato adelantada', USUARIO_EMAIL],
  ])
  expect(oportunidad(tres.id)[0]).toBe('Ganada') // corregir una fecha no reabre ni toca el cierre
  expect(historialEstados(tres.id)).toHaveLength(2)
})

// ---- Prueba 4 ---------------------------------------------------------------------------------------------------

test('4. cierre anticipado: queda cerrada con su motivo y usuario, y se ven las vacantes sin cubrir', async ({ page }) => {
  const titulo = `Smoke P2 Anticipado ${S}`
  const id = await crearBusquedaPorUI(page, titulo, 3)
  await personaEnIngreso(api, id, { confirmar: true, prefijo: 'Ant' }) // 1 de 3 cubierta (preparación, igual que en 23)
  await page.reload()
  await expect(page.getByTestId('vacantes-cubiertas')).toHaveText('1 cubierta(s)')
  await expect(page.getByTestId('vacantes-pendientes')).toHaveText('2 pendiente(s)')

  await page.getByTestId('cerrar-anticipado').click()
  const modal = page.getByTestId('modal-motivo-estado')
  await modal.getByTestId('motivo-categoria').selectOption('cubierta_otro_medio')
  await modal.getByTestId('motivo-descripcion').fill('El cliente cubrió las otras dos posiciones por su cuenta')
  await capturar(page, 'p4-modal-cierre-anticipado.png')
  await modal.getByTestId('motivo-confirmar').click()

  await expect(page.getByTestId('cierre-anticipado')).toBeVisible()
  await expect(page.getByTestId('aviso-busqueda-ganada')).toContainText('Cerrada anticipadamente')
  const ultimo = movimientos(page).last()
  await expect(ultimo).toContainText('Ganada')
  await expect(ultimo).toContainText('Cierre anticipado con vacantes pendientes')
  await expect(ultimo).not.toContainText('Cierre automático')
  await expect(ultimo).toContainText('Posición cubierta por otro medio')
  await expect(ultimo).toContainText('El cliente cubrió las otras dos posiciones por su cuenta')
  await expect(ultimo).toContainText(USUARIO_NOMBRE)
  await expect(page.getByTestId('vacantes-cubiertas')).toHaveText('1 cubierta(s)')
  await expect(page.getByTestId('vacantes-pendientes')).toHaveText('2 pendiente(s)') // no figura como totalmente incorporada
  await capturar(page, 'p4-ficha-cierre-anticipado.png', true)

  // PostgreSQL
  expect(oportunidad(id)).toEqual(['Ganada', '3'])
  const estados = historialEstados(id)
  expect(estados.map((e) => e.slice(0, 5))).toEqual([
    ['', 'Abierta', '', '', USUARIO_EMAIL],
    ['Abierta', 'Ganada', 'cubierta_otro_medio', 'El cliente cubrió las otras dos posiciones por su cuenta', USUARIO_EMAIL],
  ])
  await expect(movimientos(page).last()).toContainText(fechaHoraPantalla(estados[1]![5]!))
  const gestiones = postulaciones(id)
  expect(gestiones).toHaveLength(1) // una sola postulación incorporada de las tres vacantes
  expect(gestiones[0]![2]).toBe(hoyArgentina())
})
