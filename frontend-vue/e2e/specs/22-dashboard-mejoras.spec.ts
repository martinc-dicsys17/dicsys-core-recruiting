import path from 'node:path'

import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { SALIDA, estadoDe, expect, test } from '../fixtures'
import { elegir } from '../helpers'

/**
 * Mejoras del Dashboard de Recruiting: tasa de aceptación de ofertas con ofertas reales (Dashboard Operativo), el área
 * de las búsquedas siempre se puede filtrar, la agrupación mensual, trimestral y anual de las evoluciones y las
 * suspendidas en el volumen (Manager Dashboard), y el equipo externo con los mismos filtros. Los datos se crean con el
 * backend dentro de la prueba; los números de la pantalla se comparan con los de la API.
 */
const SUFIJO = Date.now().toString(36)
const AREA = `Area Sin Departamento ${SUFIJO}`
const HOY = new Date()
const ANIO = String(HOY.getFullYear())
const MES = `${ANIO}-${String(HOY.getMonth() + 1).padStart(2, '0')}`
const FECHA = `${MES}-${String(HOY.getDate()).padStart(2, '0')}`
const CAPTURAS = path.join(SALIDA, 'capturas-dashboard-mejoras')

interface Metricas {
  opciones: { areas: string[] }
  cancelacion: { busquedas_abiertas: number }
  aceptacion_ofertas: {
    disponible: boolean
    tasa: number | null
    ofertas_realizadas: number
    ofertas_aceptadas: number
    ofertas_pendientes: number
    ofertas_rechazadas: number
  }
  filtros: { agrupacion: string }
  tiempo_cierre: { evolucion: { mes: string }[] }
  embudo: { evolucion: { mes: string }[] }
  gerencial: { volumen: { suspendidas: number }[] } | null
}

async function metricasApi(page: Page, query: Record<string, string>): Promise<Metricas> {
  const respuesta = await page.request.get(`/api/v1/recruiting/dashboard/metricas?${new URLSearchParams(query)}`)
  expect(respuesta.status()).toBe(200)
  return (await respuesta.json()) as Metricas
}

test.beforeAll(async () => {
  const api = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
  const busqueda = await api.post<{ id: string }>('/recruiting/oportunidades', {
    cliente: 'Cliente Mejoras E2E',
    titulo: `Mejoras E2E ${SUFIJO}`,
    estado: 'Abierta',
    area: AREA,
    seniority: 'Senior',
    modalidad: 'Remoto',
    vacantes: 1,
    skills: [],
    habilidades: [],
    skills_deseadas: [],
  })
  // Una oferta aceptada, una rechazada y una pendiente: 1 de 3 aceptadas (33,3 %)
  for (const [clave, respuesta] of [['acepta', 'Aceptada'], ['rechaza', 'Rechazada'], ['pendiente', null]] as const) {
    const candidato = await api.post<{ id: string }>('/recruiting/candidatos', {
      nombre: 'Mejora',
      apellido: `${clave}${SUFIJO}`,
      email: `mejora.${clave}.${SUFIJO}@example.com`,
      telefono: '+5493515550177',
      seniority: 'Senior',
    })
    await api.post(`/recruiting/oportunidades/${busqueda.id}/candidatos`, { candidato_id: candidato.id })
    const oferta = await api.post<{ id: string }>(`/recruiting/oportunidades/${busqueda.id}/candidatos/${candidato.id}/ofertas`, {
      fecha_envio: FECHA,
    })
    if (respuesta) await api.put(`/recruiting/ofertas/${oferta.id}/respuesta`, { estado: respuesta, fecha_respuesta: FECHA })
  }
  // Una búsqueda suspendida de la misma área, para el volumen
  await api.post('/recruiting/oportunidades', {
    cliente: 'Cliente Mejoras E2E',
    titulo: `Mejoras suspendida ${SUFIJO}`,
    estado: 'Suspendida',
    area: AREA,
    seniority: 'Senior',
    modalidad: 'Remoto',
    vacantes: 1,
    skills: [],
    habilidades: [],
    skills_deseadas: [],
  })
})

test.describe('Dashboard Operativo', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('la tasa de aceptación se calcula con las ofertas registradas y muestra su detalle', async ({ page }) => {
    await page.goto(`/recruiting/dashboard?periodo=${MES}&area=${encodeURIComponent(AREA)}`)
    await expect(page.getByTestId('vista-operativa')).toBeVisible()
    const api = (await metricasApi(page, { periodo: MES, area: AREA })).aceptacion_ofertas
    expect(api).toMatchObject({ disponible: true, ofertas_realizadas: 3, ofertas_aceptadas: 1, ofertas_pendientes: 1, ofertas_rechazadas: 1 })
    expect(api.tasa).toBe(33.3)

    const tarjeta = page.getByTestId('kpi-ofertas')
    await expect(page.getByTestId('kpi-ofertas-valor')).toContainText('33,3 %')
    await expect(tarjeta).toContainText('1 aceptada de 3 enviadas · 1 pendiente · 1 rechazada')
    await expect(tarjeta).not.toContainText('No disponible')
    await page.screenshot({ path: path.join(CAPTURAS, 'operativo-aceptacion.png'), fullPage: true })
  })

  test('sin ofertas en el período es «Sin datos», no un 0 %', async ({ page }) => {
    await page.goto(`/recruiting/dashboard?periodo=2001-01`)
    await expect(page.getByTestId('vista-operativa')).toBeVisible()
    await expect(page.getByTestId('kpi-ofertas-valor')).toHaveText(/Sin datos/)
    await expect(page.getByTestId('kpi-ofertas')).toContainText('No hay ofertas enviadas en el período')
  })

  test('el selector de agrupación no está en la vista operativa y la URL no la cambia', async ({ page }) => {
    await page.goto(`/recruiting/dashboard?periodo=${ANIO}&agrupacion=trimestre`)
    await expect(page.getByTestId('vista-operativa')).toBeVisible()
    await expect(page.getByTestId('filtro-agrupacion')).toHaveCount(0)
    expect((await metricasApi(page, { periodo: ANIO })).filtros.agrupacion).toBe('mes')
  })
})

test.describe('Manager Dashboard', () => {
  test.use({ storageState: estadoDe('admin') })

  test('el filtro de área alcanza a todas las búsquedas, también a las que no tienen departamento', async ({ page }) => {
    await page.goto(`/recruiting/dashboard?periodo=todos`)
    await expect(page.getByTestId('vista-manager')).toBeVisible()
    const todas = await metricasApi(page, { periodo: 'todos' })
    expect(todas.opciones.areas).toContain(AREA)
    let suma = 0
    for (const area of todas.opciones.areas) suma += (await metricasApi(page, { periodo: 'todos', area })).cancelacion.busquedas_abiertas
    expect(suma).toBe(todas.cancelacion.busquedas_abiertas) // ninguna búsqueda se pierde ni se cuenta dos veces

    await page.getByTestId('filtro-area').click()
    await expect(page.getByRole('option', { name: AREA, exact: true })).toBeVisible()
    await page.keyboard.press('Escape')
  })

  test('agrupar las evoluciones por trimestre y por año, y ocultar el selector con un solo mes', async ({ page }) => {
    await page.goto(`/recruiting/dashboard?periodo=${ANIO}`)
    await expect(page.getByTestId('vista-manager')).toBeVisible()
    await expect(page.getByTestId('panel-evolucion-cierre')).toContainText('por mes de cierre')

    await elegir(page, 'filtro-agrupacion', 'Trimestral')
    await expect(page).toHaveURL(/agrupacion=trimestre/)
    await expect(page.getByTestId('panel-evolucion-cierre')).toContainText('por trimestre de cierre (fecha del cierre)')
    await expect(page.getByTestId('panel-evolucion-embudo')).toContainText('por trimestre en que la postulación entró al proceso')
    const trimestral = await metricasApi(page, { periodo: ANIO, agrupacion: 'trimestre' })
    expect(trimestral.tiempo_cierre.evolucion.map((m) => m.mes)).toEqual([1, 2, 3, 4].slice(0, Math.floor(HOY.getMonth() / 3) + 1).map((n) => `${ANIO}-T${n}`))
    await page.screenshot({ path: path.join(CAPTURAS, 'gerencial-trimestral.png'), fullPage: true })

    await elegir(page, 'filtro-agrupacion', 'Anual')
    await expect(page.getByTestId('panel-evolucion-cierre')).toContainText('por año de cierre')
    expect((await metricasApi(page, { periodo: ANIO, agrupacion: 'anio' })).embudo.evolucion.map((m) => m.mes)).toEqual([ANIO])
    await page.screenshot({ path: path.join(CAPTURAS, 'gerencial-anual.png'), fullPage: true })

    await page.goto(`/recruiting/dashboard?periodo=${MES}&agrupacion=trimestre`)
    await expect(page.getByTestId('vista-manager')).toBeVisible()
    await expect(page.getByTestId('filtro-agrupacion')).toHaveCount(0)
  })

  test('el volumen muestra las suspendidas como una categoría aparte', async ({ page }) => {
    await page.goto(`/recruiting/dashboard?periodo=${MES}&area=${encodeURIComponent(AREA)}`)
    await expect(page.getByTestId('panel-volumen')).toContainText('Suspendidas')
    const api = await metricasApi(page, { periodo: MES, area: AREA })
    expect(api.gerencial!.volumen.map((v) => v.suspendidas)).toEqual([1])
    await page.getByTestId('panel-volumen').screenshot({ path: path.join(CAPTURAS, 'volumen-suspendidas.png') })
  })

  test('el equipo externo recibe el período, el área y el seniority de los filtros', async ({ page }) => {
    const pedido = page.waitForRequest((r) => r.url().includes('/recruiting/manager-dashboard'))
    await page.goto(`/recruiting/dashboard?periodo=todos-${MES.slice(5)}&area=${encodeURIComponent(AREA)}&seniority=Senior`)
    const url = new URL((await pedido).url())
    expect(Object.fromEntries(url.searchParams)).toEqual({ periodo: `todos-${MES.slice(5)}`, area: AREA, seniority: 'Senior' })
    await expect(page.getByTestId('panel-externos')).toContainText('Respeta el período, el área y el seniority')
    await expect(page.getByTestId('panel-externos')).toBeVisible()
  })
})
