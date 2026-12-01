import path from 'node:path'

import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { estadoDe, expect, SALIDA, semilla, test } from '../fixtures'
import { hoyArgentina, personaEnIngreso } from '../incorporaciones'
import { sql } from '../stack'

/**
 * Historial de estados de las búsquedas, incorporación real de cada postulación y búsquedas con varias vacantes: llegar a
 * Ingreso no cierra la búsqueda, la incorporación se confirma (y se corrige con motivo) desde el Pipeline, la búsqueda se
 * cierra como Ganada al confirmar la última vacante, suspender y reabrir dejan su historial con el motivo, y el usuario
 * EXTERNO no opera nada de esto. Los datos se crean con el backend dentro de la prueba, sobre la base aislada.
 */
const SUFIJO = Date.now().toString(36)
const CAPTURAS = path.join(SALIDA, 'capturas-estados-incorporaciones')

interface Creada {
  id: string
  titulo: string
}
interface Persona {
  id: string
  nombre: string
}
interface Incorporacion {
  confirmada: boolean
  fecha_incorporacion: string | null
  ingreso_confirmado_por: string | null
  fecha_incorporacion_actualizada_por: string | null
  vacantes_cubiertas: number
  vacantes_pendientes: number
  busqueda_estado: string
  historial: { fecha_anterior: string | null; fecha_nueva: string; motivo: string | null }[]
}

let api: ClienteApi
const alta = (titulo: string, vacantes: number) =>
  api.post<Creada>('/recruiting/oportunidades', {
    cliente: 'Cliente Incorporaciones E2E',
    titulo,
    estado: 'Abierta',
    seniority: 'Semi Senior',
    modalidad: 'Hibrido',
    vacantes,
    skills: [],
    habilidades: [],
    skills_deseadas: [],
  })
const incorporacion = (busquedaId: string, personaId: string) =>
  api.get<Incorporacion>(`/recruiting/oportunidades/${busquedaId}/candidatos/${personaId}/incorporacion`)
const buscar = (id: string) => api.get<{ estado: string; cierre: string | null; vacantes_cubiertas: number }>(`/recruiting/oportunidades/${id}`)
const fila = (page: Page, p: Persona) => page.getByTestId('fila-candidato').filter({ hasText: p.nombre })
async function abrirPipeline(page: Page, id: string, titulo: string): Promise<void> {
  await page.goto(`/recruiting/oportunidades/${id}/pipeline`)
  await expect(page.getByTestId('pipeline-titulo')).toHaveText(titulo)
}
const toast = (page: Page) => page.getByTestId('toast')
/** Captura con la animación de entrada de los modales ya terminada (si no, el panel sale a medio desvanecer). */
async function capturar(page: Page, nombre: string, completa = false): Promise<void> {
  await page.waitForTimeout(700)
  await page.screenshot({ path: path.join(CAPTURAS, nombre), fullPage: completa })
}

test.beforeAll(async () => {
  api = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
})

test.describe('incorporación real desde el Pipeline (tres vacantes)', () => {
  test.use({ storageState: estadoDe('autorizado') })
  let busqueda: Creada
  const personas: Persona[] = []

  test.beforeAll(async () => {
    busqueda = await alta(`Tres Vacantes E2E ${SUFIJO}`, 3)
    // La búsqueda se abrió hace un mes: así hay una fecha anterior válida para corregir
    sql(`update recruiting_oportunidades set fecha_creacion = current_date - 30 where id='${busqueda.id}'`)
    for (let i = 0; i < 4; i++) personas.push(await personaEnIngreso(api, busqueda.id, { prefijo: 'Tres' }))
  })

  test('confirmar, corregir con motivo y ver el historial; la búsqueda se cierra recién con la tercera', async ({ page }) => {
    await abrirPipeline(page, busqueda.id, busqueda.titulo)
    // Cuatro personas en Ingreso, ninguna confirmada: la búsqueda sigue abierta
    for (const p of personas) await expect(fila(page, p).getByTestId('incorporacion-badge')).toHaveText('Ingreso: incorporación pendiente')
    await expect(page.getByTestId('estado-busqueda')).toHaveText('Abierta')
    await expect(page.getByTestId('vacantes-pipeline')).toContainText('cubiertas: 0')
    await capturar(page, 'pipeline-antes.png')

    // 1.ª incorporación
    await fila(page, personas[0]!).getByTestId('incorporacion').click()
    const modal = page.getByTestId('modal-incorporacion')
    await expect(modal).toContainText(personas[0]!.nombre)
    await expect(modal.getByTestId('incorporacion-vacantes')).toContainText('0 de 3')
    await capturar(page, 'modal-confirmar.png')
    // Una fecha futura no se puede confirmar
    await modal.getByTestId('incorporacion-fecha-input').fill('2999-01-01')
    await expect(modal.getByTestId('incorporacion-error')).toHaveText('La fecha de incorporación no puede ser futura.')
    await expect(modal.getByTestId('confirmar-incorporacion-guardar')).toBeDisabled()
    const fecha = hoyArgentina()
    await modal.getByTestId('incorporacion-fecha-input').fill(fecha)
    await modal.getByTestId('incorporacion-observacion').fill('Firmó contrato')
    await modal.getByTestId('confirmar-incorporacion-guardar').click()
    await expect(toast(page)).toContainText('Vacantes cubiertas: 1 de 3.')
    await expect(modal.getByTestId('incorporacion-estado')).toHaveText('Confirmada')
    await expect(modal.getByTestId('incorporacion-confirmo')).toContainText(`Confirmada por`)
    const primera = await incorporacion(busqueda.id, personas[0]!.id)
    expect(primera).toMatchObject({ confirmada: true, fecha_incorporacion: fecha, vacantes_cubiertas: 1, vacantes_pendientes: 2 })
    expect(primera.ingreso_confirmado_por).toBeTruthy()
    expect(primera.historial).toHaveLength(1)

    // Corrección: pide motivo y deja una fila nueva sin pisar la confirmación original
    const antes = new Date(`${fecha}T12:00:00`)
    antes.setDate(antes.getDate() - 3)
    const corregida = antes.toISOString().slice(0, 10)
    await modal.getByTestId('incorporacion-fecha-nueva').fill(corregida)
    await modal.getByTestId('incorporacion-motivo-correccion').fill('Alta en la obra social')
    await modal.getByTestId('corregir-incorporacion').click()
    await expect(toast(page)).toContainText('Se corrigió la fecha de incorporación')
    await expect(modal.getByTestId('incorporacion-corrigio')).toBeVisible()
    await expect(modal.getByTestId('incorporacion-historial').locator('li')).toHaveCount(2)
    await capturar(page, 'modal-historial.png')
    const luego = await incorporacion(busqueda.id, personas[0]!.id)
    expect(luego.fecha_incorporacion).toBe(corregida)
    expect(luego.ingreso_confirmado_por).toBe(primera.ingreso_confirmado_por)
    expect(luego.fecha_incorporacion_actualizada_por).toBeTruthy()
    expect(luego.historial.map((h) => [h.fecha_anterior, h.fecha_nueva, h.motivo])).toEqual([
      [null, fecha, 'Firmó contrato'],
      [fecha, corregida, 'Alta en la obra social'],
    ])
    await page.getByTestId('modal-incorporacion').getByText('Cerrar', { exact: true }).click()
    await expect(fila(page, personas[0]!).getByTestId('incorporacion-badge')).toContainText('Incorporado el')
    await capturar(page, 'pipeline-primera-confirmada.png')

    // 2.ª y 3.ª: la búsqueda se cierra al cubrir la tercera, no antes
    await api.post(`/recruiting/oportunidades/${busqueda.id}/candidatos/${personas[1]!.id}/incorporacion`, { fecha_incorporacion: fecha })
    expect((await buscar(busqueda.id)).estado).toBe('Abierta')
    await api.post(`/recruiting/oportunidades/${busqueda.id}/candidatos/${personas[2]!.id}/incorporacion`, { fecha_incorporacion: fecha })
    expect(await buscar(busqueda.id)).toMatchObject({ estado: 'Ganada', cierre: 'vacantes_cubiertas', vacantes_cubiertas: 3 })

    // Una cuarta incorporación se rechaza (409) y la fila de la cuarta persona sigue sin confirmar
    const cuarta = await api.pedir(
      'POST',
      `/recruiting/oportunidades/${busqueda.id}/candidatos/${personas[3]!.id}/incorporacion`,
      { fecha_incorporacion: fecha },
      [409],
    )
    expect(cuarta.estado).toBe(409)
    expect((await incorporacion(busqueda.id, personas[3]!.id)).confirmada).toBe(false)

    // La pantalla refleja el cierre y la cuarta persona ya no puede confirmarse
    await page.reload()
    await expect(page.getByTestId('aviso-busqueda-ganada')).toContainText('Se cubrieron todas las vacantes (3 de 3)')
    await fila(page, personas[3]!).getByTestId('incorporacion').click()
    await expect(page.getByTestId('modal-incorporacion').getByTestId('incorporacion-no-confirmable')).toContainText('ya está cerrada')
    await page.getByTestId('modal-incorporacion').getByText('Cerrar', { exact: true }).click()

    // La ficha: vacantes y el historial de estados con el cierre automático
    await page.goto(`/recruiting/oportunidades/${busqueda.id}`)
    await expect(page.getByTestId('vacantes-cubiertas')).toHaveText('3 cubierta(s)')
    await expect(page.getByTestId('vacantes-pendientes')).toHaveText('0 pendiente(s)')
    const cierre = page.getByTestId('movimiento-estado').last()
    await expect(cierre).toContainText('Ganada')
    await expect(cierre).toContainText('Cierre automático: se cubrieron todas las vacantes')
    await capturar(page, 'ficha-ganada.png', true)

    // Auditoría en la base: 3 confirmaciones + 1 corrección, y una sola fila de cierre
    expect(sql(`select count(*) from recruiting_historial_incorporaciones where gestion_id in (select id from "recruiting_gestionBusqueda" where oportunidad_id='${busqueda.id}')`)[0]?.[0]).toBe('4')
    expect(sql(`select count(*) from recruiting_historial_estados_busqueda where oportunidad_id='${busqueda.id}' and estado_nuevo='Ganada'`)[0]?.[0]).toBe('1')
  })
})

test.describe('estados de la búsqueda: suspender, reabrir y cancelar con su historial', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('el historial de la ficha cuenta qué pasó y quién lo hizo, sin pisar los motivos anteriores', async ({ page }) => {
    const b = await alta(`Estados E2E ${SUFIJO}`, 1)
    await page.goto(`/recruiting/oportunidades/${b.id}`)
    await expect(page.getByTestId('movimiento-estado')).toHaveCount(1)
    await expect(page.getByTestId('movimiento-estado').first()).toContainText('Alta de la búsqueda')
    await expect(page.getByTestId('movimiento-estado').first()).toContainText('Administrador')

    // Suspender (con motivo), reabrir y cancelar (con otro motivo)
    for (const [destino, categoria, texto] of [
      ['Suspendida', 'cambio_prioridades', 'Cambio el foco del trimestre'],
      ['Abierta', '', ''],
      ['Cancelada', 'decision_recruiting', 'Ya no se necesita'],
    ] as const) {
      await page.getByTestId('editar').click()
      await page.getByTestId('estado-editar').selectOption(destino)
      await page.getByTestId('guardar-cambios').click()
      if (categoria) {
        const modal = page.getByTestId('modal-motivo-estado')
        await modal.getByTestId('motivo-categoria').selectOption(categoria)
        await modal.getByTestId('motivo-descripcion').fill(texto)
        await capturar(page, `modal-motivo-${destino}.png`)
        await modal.getByTestId('motivo-confirmar').click()
      }
      await expect(page.getByTestId('toast')).toHaveText('Búsqueda actualizada correctamente.')
    }
    await expect(page.getByTestId('movimiento-estado')).toHaveCount(4)
    await capturar(page, 'historial-estados.png', true)

    const filas = sql(
      `select estado_anterior, estado_nuevo, coalesce(motivo_categoria,''), coalesce(motivo_descripcion,'') from recruiting_historial_estados_busqueda where oportunidad_id='${b.id}' order by fecha_cambio, created_at`,
    )
    expect(filas).toEqual([
      ['', 'Abierta', '', ''],
      ['Abierta', 'Suspendida', 'cambio_prioridades', 'Cambio el foco del trimestre'],
      ['Suspendida', 'Abierta', '', ''],
      ['Abierta', 'Cancelada', 'decision_recruiting', 'Ya no se necesita'],
    ])
  })
})

test.describe('cierre anticipado desde la ficha', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('pide motivo, queda Ganada con vacantes pendientes y el historial lo distingue del cierre por vacantes', async ({ page }) => {
    const b = await alta(`Anticipado E2E ${SUFIJO}`, 2)
    await personaEnIngreso(api, b.id, { confirmar: true, prefijo: 'Ant' })
    await page.goto(`/recruiting/oportunidades/${b.id}`)
    await expect(page.getByTestId('vacantes-cubiertas')).toHaveText('1 cubierta(s)')
    await page.getByTestId('cerrar-anticipado').click()
    const modal = page.getByTestId('modal-motivo-estado')
    await modal.getByTestId('motivo-categoria').selectOption('cubierta_otro_medio')
    await modal.getByTestId('motivo-descripcion').fill('El cliente cubrió la segunda posición con personal propio')
    await capturar(page, 'modal-cierre-anticipado.png')
    await modal.getByTestId('motivo-confirmar').click()
    await expect(page.getByTestId('cierre-anticipado')).toBeVisible()
    await expect(page.getByTestId('movimiento-estado').last()).toContainText('Cierre anticipado con vacantes pendientes')
    await capturar(page, 'ficha-cierre-anticipado.png', true)
    expect(await buscar(b.id)).toMatchObject({ estado: 'Ganada', cierre: 'anticipado', vacantes_cubiertas: 1 })
  })
})

test.describe('usuario EXTERNO', () => {
  test('el backend no le deja operar incorporaciones ni ver el historial de estados de una búsqueda', async () => {
    const b = await alta(`Externo Incorporaciones E2E ${SUFIJO}`, 1)
    const p = await personaEnIngreso(api, b.id, { prefijo: 'Ext' })
    const externo = semilla().usuarios.externo
    const comoExterno = await ClienteApi.ingresar(externo.email, externo.password)
    const cuerpo = { fecha_incorporacion: hoyArgentina() }
    // El externo de la semilla no tiene la búsqueda asignada ni los permisos de Pipeline y Búsquedas: se rechaza todo
    const base = `/recruiting/oportunidades/${b.id}`
    expect((await comoExterno.pedir('POST', `${base}/candidatos/${p.id}/incorporacion`, cuerpo, [403])).estado).toBe(403)
    expect((await comoExterno.pedir('GET', `${base}/candidatos/${p.id}/incorporacion`, undefined, [403])).estado).toBe(403)
    expect((await comoExterno.pedir('GET', `${base}/historial-estados`, undefined, [403])).estado).toBe(403)
    expect((await incorporacion(b.id, p.id)).confirmada).toBe(false)
  })
})
