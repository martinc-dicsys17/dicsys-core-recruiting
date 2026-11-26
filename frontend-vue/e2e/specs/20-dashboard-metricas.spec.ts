import path from 'node:path'

import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { SALIDA, estadoDe, expect, ingresar, semilla, test } from '../fixtures'
import { elegir } from '../helpers'
import { sql } from '../stack'

/**
 * Dashboard de Recruiting (métricas): el ítem «Dashboard Recruiting» abre la pantalla Vue para todos los perfiles con
 * el ítem, salvo admin@admin.com, que sigue en su Manager Dashboard. Filtros de período, área y seniority en la URL,
 * vistas operativa y gerencial sobre la misma respuesta, y los números de la pantalla iguales a los de la API (los
 * cálculos se prueban en backend/tests/integration/test_recruiting_dashboard_metricas.py).
 */

const HOY = new Date()
const ANIO = String(HOY.getFullYear())
const MES = `${ANIO}-${String(HOY.getMonth() + 1).padStart(2, '0')}`
const CAPTURAS = path.join(SALIDA, 'capturas-dashboard')

interface Metricas {
  filtros: { periodo: { etiqueta: string } }
  opciones: { areas: string[]; seniorities: string[] }
  embudo: { postulaciones: number; conversion_disponible: boolean; etapas: { clave: string; cantidad: number }[] }
  cancelacion: { busquedas_abiertas: number; canceladas: number; suspendidas: number }
  tiempo_cierre: { busquedas_cerradas: number }
}

async function metricasApi(page: Page, query: Record<string, string>): Promise<Metricas> {
  const respuesta = await page.request.get(`/api/v1/recruiting/dashboard/metricas?${new URLSearchParams(query)}`)
  expect(respuesta.status()).toBe(200)
  return (await respuesta.json()) as Metricas
}

async function abrirDashboard(page: Page, query = ''): Promise<void> {
  await page.goto(`/recruiting/dashboard${query}`)
  await expect(page).toHaveURL(/\/v2\/recruiting\/dashboard/)
  await expect(page.getByRole('heading', { level: 1, name: 'Dashboard Recruiting' })).toBeVisible()
  await expect(page.getByTestId('resumen-filtros')).toBeVisible()
}

/** Los números visibles de la pantalla son los de la API para los mismos filtros. */
async function coincideConLaApi(page: Page, api: Metricas): Promise<void> {
  await expect(page.getByTestId('resumen-filtros')).toContainText(api.filtros.periodo.etiqueta)
  await expect(page.getByTestId('cancelacion-abiertas')).toHaveText(String(api.cancelacion.busquedas_abiertas))
  await expect(page.getByTestId('cancelacion-canceladas')).toHaveText(String(api.cancelacion.canceladas))
  await expect(page.getByTestId('kpi-postulaciones-valor')).toHaveText(
    api.embudo.postulaciones ? String(api.embudo.postulaciones) : /Sin datos/,
  )
  if (api.embudo.postulaciones && api.embudo.conversion_disponible) {
    for (const etapa of api.embudo.etapas) {
      await expect(page.getByTestId(`embudo-cantidad-${etapa.clave}`)).toHaveText(String(etapa.cantidad))
    }
  }
}

test.describe('perfil de Recruiting (reclutador)', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('el ítem del menú abre las métricas del mes actual, con los números de la API', async ({ page }) => {
    await abrirDashboard(page)
    await expect(page.getByTestId('vista-operativa')).toBeVisible()
    await expect(page.getByTestId('pestana-operativa')).toHaveAttribute('aria-selected', 'true')
    await coincideConLaApi(page, await metricasApi(page, { periodo: MES }))
    // la aceptación de ofertas no se inventa: el sistema no registra ofertas
    await expect(page.getByTestId('kpi-ofertas-valor')).toHaveText(/No disponible/)
    await expect(page.getByTestId('ofertas-motivo')).toContainText('no registra ofertas')
    await expect(page.getByTestId('cancelacion-limitacion')).toContainText('no guarda cuándo')
    await page.screenshot({ path: path.join(CAPTURAS, 'operativa.png'), fullPage: true })
  })

  test('los filtros se combinan, quedan en la URL y se conservan al pasar a la vista gerencial', async ({ page }) => {
    await abrirDashboard(page)

    await page.getByTestId('filtro-tipo-periodo').getByText('Año', { exact: true }).click()
    await expect(page).toHaveURL(new RegExp(`periodo=${ANIO}(&|$)`))
    await expect(page.getByTestId('resumen-filtros')).toContainText(`Año ${ANIO}`)

    const opciones = (await metricasApi(page, { periodo: ANIO })).opciones
    const seniority = opciones.seniorities[0]
    const area = opciones.areas[0]
    expect(seniority && area, 'la semilla E2E crea búsquedas con área y seniority').toBeTruthy()
    await elegir(page, 'filtro-seniority', seniority!)
    await expect(page).toHaveURL(/seniority=/)
    await elegir(page, 'filtro-area', area!)
    await expect(page).toHaveURL(/area=/)
    await coincideConLaApi(page, await metricasApi(page, { periodo: ANIO, area: area!, seniority: seniority! }))

    await page.getByTestId('pestana-gerencial').click()
    await expect(page.getByTestId('vista-gerencial')).toBeVisible()
    const url = new URL(page.url())
    expect(Object.fromEntries(url.searchParams)).toEqual({ periodo: ANIO, area: area!, seniority: seniority!, vista: 'gerencial' })
    await expect(page.getByTestId('gerencial-ofertas-valor')).toHaveText(/No disponible/)
    await expect(page.getByTestId('gerencial-embudo')).toBeVisible()
    await page.screenshot({ path: path.join(CAPTURAS, 'gerencial-filtrado.png'), fullPage: true })

    await page.getByTestId('filtros-restablecer').click()
    await expect(page).toHaveURL(new RegExp(`periodo=${MES}&vista=gerencial$`))
    await expect(page.getByTestId('vista-gerencial')).toBeVisible()
  })

  test('una consulta compartida abre el mismo período y la misma vista', async ({ page }) => {
    await abrirDashboard(page, `?periodo=${ANIO}-T4&vista=gerencial`)
    await expect(page).toHaveURL(new RegExp(`periodo=${ANIO}-T4`))
    await expect(page.getByTestId('pestana-gerencial')).toHaveAttribute('aria-selected', 'true')
    await expect(page.getByTestId('resumen-filtros')).toContainText(`4.º trimestre de ${ANIO}`)
    await expect(page.getByTestId('vista-gerencial')).toBeVisible()
    // con cierres en el período, el gráfico mensual muestra datos (un promedio de 0 días es un dato, no «Sin datos»)
    const api = await metricasApi(page, { periodo: `${ANIO}-T4` })
    await expect(page.getByTestId('gerencial-grafico-cierre-vacio')).toHaveCount(api.tiempo_cierre.busquedas_cerradas ? 0 : 1)
    await expect(page.getByTestId('gerencial-grafico-postulaciones-vacio')).toHaveCount(api.embudo.postulaciones ? 0 : 1)
    await page.screenshot({ path: path.join(CAPTURAS, 'gerencial.png'), fullPage: true })
  })

  test('«Actividad y avisos» conserva el dashboard anterior', async ({ page }) => {
    await abrirDashboard(page)
    await page.getByTestId('enlace-actividad').click()
    await expect(page).toHaveURL(/\/recruiting\/dashboard\/actividad$/)
    await expect(page.getByTestId('kpi-busquedas_activas-valor')).toBeVisible()
    await page.getByTestId('volver-metricas').click()
    await expect(page).toHaveURL(/\/v2\/recruiting\/dashboard/)
  })
})

test.describe('perfil con solo el ítem Dashboard', () => {
  test.use({ storageState: estadoDe('sinPermiso') })

  test('entra al dashboard de métricas aunque no tenga otros ítems de Recruiting', async ({ page }) => {
    await abrirDashboard(page)
    await coincideConLaApi(page, await metricasApi(page, { periodo: MES }))
  })
})

test.describe('grupo sin el ítem Dashboard (EXTERNOS de la semilla)', () => {
  test.use({ storageState: estadoDe('externo') })

  test('el permiso por grupo se respeta en Flask, en /v2 y en la API', async ({ page, monitor }) => {
    monitor.permitir(/^403 GET \/(recruiting|v2\/recruiting)\/dashboard$/)
    expect((await page.goto('/recruiting/dashboard'))?.status()).toBe(403)
    expect((await page.goto('/v2/recruiting/dashboard'))?.status()).toBe(403)
    expect((await page.request.get(`/api/v1/recruiting/dashboard/metricas?periodo=${MES}`)).status()).toBe(403)
  })
})

test.describe('EXTERNOS con el ítem Dashboard', () => {
  // Sesión nueva: Flask guarda los permisos en la sesión, y el ítem se le da al grupo recién acá
  test.use({ storageState: { cookies: [], origins: [] } })
  const permisos = (...m: string[]) => ({ permisos: m.map((modulo) => ({ modulo, tiene_acceso: true })) })
  let admin: ClienteApi
  let grupo = ''
  let originales: string[] = []
  const busquedaAsignada = () => semilla().busquedas['sin-coincidencia']!.id

  test.beforeAll(async () => {
    admin = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
    const { grupos } = await admin.get<{ grupos: { id: string; nombre: string }[] }>('/permisos/grupos')
    grupo = grupos.find((g) => g.nombre === 'EXTERNOS')!.id
    originales = sql(
      `select modulo from core_permisos_modulo where grupo_id='${grupo}' and tiene_acceso and deleted_at is null order by modulo`,
    ).map((f) => f[0]!)
    await admin.put(`/permisos/grupos/${grupo}/permisos`, permisos(...originales, 'recruiting.dashboard'))
    const externoId = sql(`select id from core_usuarios where email='${semilla().usuarios.externo.email}'`)[0]![0]!
    await admin.put(`/recruiting/oportunidades/${busquedaAsignada()}/externo`, { externo_id: externoId })
  })

  test.afterAll(async () => {
    await admin.pedir('DELETE', `/recruiting/oportunidades/${busquedaAsignada()}/externo`, undefined, [200, 204])
    await admin.put(`/permisos/grupos/${grupo}/permisos`, permisos(...originales))
  })

  test('entra al dashboard desde el ítem y ve solo las métricas de su búsqueda asignada', async ({ page }) => {
    await ingresar(page, semilla().usuarios.externo)
    await abrirDashboard(page)
    const propias = await metricasApi(page, { periodo: MES })
    expect(propias.cancelacion.busquedas_abiertas).toBe(1) // solo la asignada, aunque la empresa tenga más
    await coincideConLaApi(page, propias)
    await expect(page.getByTestId('dashboard-notas')).toContainText('tenés asignadas')
  })
})

test.describe('admin@admin.com', () => {
  test.use({ storageState: estadoDe('admin') })

  test('sigue usando solo su Manager Dashboard', async ({ page }) => {
    for (const ruta of ['/recruiting/dashboard', '/v2/recruiting/dashboard', '/recruiting/dashboard/actividad']) {
      await page.goto(ruta)
      await expect(page).toHaveURL(/\/recruiting\/dashboard\/manager$/)
    }
    await expect(page.getByTestId('recruiting-manager-dashboard')).toBeVisible()
    const api = await page.request.get(`/api/v1/recruiting/dashboard/metricas?periodo=${MES}`)
    expect(api.status()).toBe(403)
    expect(await api.json()).toEqual({ detail: 'Esta cuenta usa el Manager Dashboard de Recruiting.' })
  })
})
