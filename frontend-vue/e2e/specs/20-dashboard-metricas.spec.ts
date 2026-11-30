import path from 'node:path'

import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { SALIDA, estadoDe, expect, ingresar, semilla, test } from '../fixtures'
import { elegir, etiquetaCombo } from '../helpers'
import { sql } from '../stack'

/**
 * Dashboard de Recruiting (métricas): el ítem «Dashboard Recruiting» abre la pantalla Vue para todos los perfiles con
 * el ítem; el rol de Dicsys Core decide cuál ven (Administrador: Manager Dashboard, con su propio título y secciones;
 * Usuario: Dashboard Recruiting, el panel operativo). La API también lo hace cumplir: `gerencial` solo para el rol
 * Administrador y /manager-dashboard con 403 para el resto. Filtros
 * de período (mes y año, cada uno con
 * «Todos»), área y seniority (del catálogo de niveles) en la URL,
 * sin selector de vistas, y los números de la pantalla iguales a los de la API (los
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
  aceptacion_ofertas: { ofertas_realizadas: number | null; ofertas_aceptadas: number | null }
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

/** Un usuario sin rol Administrador ve el panel operativo y la API no le da nada del Manager Dashboard. */
async function sinManager(page: Page): Promise<void> {
  await expect(page.getByTestId('dashboard-tipo')).toHaveText('Operativo')
  await expect(page.getByTestId('vista-operativa')).toBeVisible()
  await expect(page.getByTestId('vista-manager')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Manager Dashboard' })).toHaveCount(0)
  const metricas = await page.request.get(`/api/v1/recruiting/dashboard/metricas?periodo=${MES}`)
  expect(((await metricas.json()) as { gerencial: unknown }).gerencial).toBeNull()
  expect((await page.request.get('/api/v1/recruiting/manager-dashboard')).status()).toBe(403)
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
    // sin selector de vistas: el contenido abre directo
    await expect(page.getByRole('tablist')).toHaveCount(0)
    await expect(page.getByText('Vista gerencial')).toHaveCount(0)
    await coincideConLaApi(page, await metricasApi(page, { periodo: MES }))
    // la aceptación de ofertas sale de las ofertas registradas; sin ninguna es «Sin datos», no un 0 % engañoso
    const ofertas = (await metricasApi(page, { periodo: MES })).aceptacion_ofertas
    if (ofertas.ofertas_realizadas) {
      await expect(page.getByTestId('kpi-ofertas')).toContainText(`${ofertas.ofertas_aceptadas} aceptadas de ${ofertas.ofertas_realizadas} enviadas`)
    } else {
      await expect(page.getByTestId('kpi-ofertas-valor')).toHaveText(/Sin datos/)
      await expect(page.getByTestId('kpi-ofertas')).toContainText('No hay ofertas enviadas en el período')
    }
    // las secciones del Manager Dashboard (rol Administrador) no se muestran al rol Usuario
    await expect(page.getByTestId('panel-volumen')).toHaveCount(0)
    await expect(page.getByTestId('panel-externos')).toHaveCount(0)
    await expect(page.getByTestId('cancelacion-limitacion')).toContainText('Se considera el estado actual, no la fecha en que ocurrió el cambio.')
    await sinManager(page)
    await page.screenshot({ path: path.join(CAPTURAS, 'operativa.png'), fullPage: true })
    await page.setViewportSize({ width: 1280, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
    await page.screenshot({ path: path.join(CAPTURAS, 'operativa-1280.png'), fullPage: true })
  })

  test('los filtros se combinan, quedan en la URL y se conservan al recargar', async ({ page }) => {
    await abrirDashboard(page)

    await elegir(page, 'filtro-mes', 'Todos los meses')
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

    const url = new URL(page.url())
    expect(Object.fromEntries(url.searchParams)).toEqual({ periodo: ANIO, area: area!, seniority: seniority! })
    await page.reload()
    await coincideConLaApi(page, await metricasApi(page, { periodo: ANIO, area: area!, seniority: seniority! }))
    await page.screenshot({ path: path.join(CAPTURAS, 'filtrado.png'), fullPage: true })

    await page.getByTestId('filtros-restablecer').click()
    await expect(page).toHaveURL(new RegExp(`periodo=${MES}$`))
  })

  test('una consulta compartida abre el mismo período (un `vista` de un enlace anterior se ignora)', async ({ page }) => {
    await abrirDashboard(page, `?periodo=${ANIO}&vista=gerencial`)
    await expect(page).toHaveURL(new RegExp(`periodo=${ANIO}`))
    await expect(page.getByTestId('resumen-filtros')).toContainText(`Año ${ANIO}`)
    await expect(page.getByTestId('vista-operativa')).toBeVisible()
    // con cierres o postulaciones en el período, los gráficos mensuales muestran datos (0 días es un dato)
    const api = await metricasApi(page, { periodo: ANIO })
    await expect(page.getByTestId('grafico-cierre-vacio')).toHaveCount(api.tiempo_cierre.busquedas_cerradas ? 0 : 1)
    await expect(page.getByTestId('grafico-postulaciones-vacio')).toHaveCount(api.embudo.postulaciones ? 0 : 1)
    await page.screenshot({ path: path.join(CAPTURAS, 'anio.png'), fullPage: true })
  })

  test('mes y año con «Todos»: los 12 meses siempre, todo el historial y un mes de todos los años', async ({ page }) => {
    await abrirDashboard(page)
    await page.getByTestId('filtro-mes').click()
    // opciones elegibles (sin los títulos de grupo): Todos los meses, los 12 meses y los 4 trimestres
    const opciones = page.locator('.p-select-option')
    await expect(opciones).toHaveCount(17)
    await expect(opciones.first()).toHaveText('Todos los meses')
    await expect(opciones.nth(12)).toHaveText('Diciembre')
    await expect(page.locator('.p-select-option-group')).toHaveText(['Período completo', 'Meses', 'Trimestres'])
    await page.keyboard.press('Escape')

    await elegir(page, 'filtro-anio', 'Todos los años')
    await expect(page).toHaveURL(new RegExp(`periodo=todos-${MES.slice(5)}(&|$)`))
    await coincideConLaApi(page, await metricasApi(page, { periodo: `todos-${MES.slice(5)}` }))

    await elegir(page, 'filtro-mes', 'Todos los meses')
    await expect(page).toHaveURL(/periodo=todos(&|$)/)
    await expect(page.getByTestId('resumen-filtros')).toContainText('Todo el historial')
    await coincideConLaApi(page, await metricasApi(page, { periodo: 'todos' }))
    await page.screenshot({ path: path.join(CAPTURAS, 'todo-el-historial.png'), fullPage: true })

    // se puede elegir un mes sin datos, y se conserva al recargar
    await elegir(page, 'filtro-mes', 'Diciembre')
    await expect(page).toHaveURL(/periodo=todos-12$/)
    await page.reload()
    await expect(etiquetaCombo(page, 'filtro-mes')).toHaveText('Diciembre')
    await expect(etiquetaCombo(page, 'filtro-anio')).toHaveText('Todos los años')
    await expect(page.getByTestId('resumen-filtros')).toContainText('Diciembre de todos los años')
    await page.screenshot({ path: path.join(CAPTURAS, 'todos-los-anios.png'), fullPage: true })
  })

  test('trimestre: los cuatro se eligen, se combinan con el año y viajan en la URL', async ({ page }) => {
    // una consulta trimestral compartida abre igual
    await abrirDashboard(page, `?periodo=${ANIO}-T4`)
    await expect(etiquetaCombo(page, 'filtro-mes')).toHaveText('T4 (Oct a Dic)')
    await expect(page.getByTestId('resumen-filtros')).toContainText(`4.º trimestre de ${ANIO}`)

    for (const n of [1, 2, 3, 4]) {
      await page.getByTestId('filtro-mes').click()
      await page.locator('.p-select-option', { hasText: `T${n} (` }).click()
      await expect(page).toHaveURL(new RegExp(`periodo=${ANIO}-T${n}$`))
      await expect(page.getByTestId('resumen-filtros')).toContainText(`${n}.º trimestre de ${ANIO}`)
    }

    await coincideConLaApi(page, await metricasApi(page, { periodo: `${ANIO}-T4` }))

    await elegir(page, 'filtro-anio', 'Todos los años')
    await expect(page).toHaveURL(/periodo=todos-T4$/)
    await expect(page.getByTestId('resumen-filtros')).toContainText('4.º trimestre de todos los años')
    await coincideConLaApi(page, await metricasApi(page, { periodo: 'todos-T4' }))
    await page.screenshot({ path: path.join(CAPTURAS, 'trimestre.png'), fullPage: true })
  })

  test('el combo de área lista los departamentos de la empresa y las áreas de las búsquedas, y no depende del período', async ({ page }) => {
    const empresa = sql("select empresa_id from recruiting_oportunidades limit 1")[0]![0]!
    // En la base AISLADA: dos departamentos de la corrida (se borran al final)
    const nombres = ['Calidad E2E', 'Marketing E2E']
    try {
      for (const nombre of nombres) {
        sql(`insert into nomina_departamentos (id, empresa_id, nombre, created_at, updated_at) values (gen_random_uuid(), '${empresa}', '${nombre}', now(), now())`)
      }
      const departamentos = sql(
        `select distinct trim(nombre) n from nomina_departamentos where empresa_id='${empresa}' and deleted_at is null order by n`,
      ).map((f) => f[0]!)
      await abrirDashboard(page)
      const api = await metricasApi(page, { periodo: MES })
      // todos los departamentos están, y las áreas de las búsquedas sin departamento equivalente también
      expect(api.opciones.areas).toEqual(expect.arrayContaining(departamentos))
      const areas = api.opciones.areas

      await page.getByTestId('filtro-area').click()
      await expect(page.getByRole('option')).toHaveText(['Todas las áreas', ...areas])
      await page.screenshot({ path: path.join(CAPTURAS, 'combo-areas.png') })
      await page.getByRole('option', { name: 'Calidad E2E', exact: true }).click()
      await expect(page).toHaveURL(/area=Calidad/)
      await coincideConLaApi(page, await metricasApi(page, { periodo: MES, area: 'Calidad E2E' }))

      // cambiar el período no cambia las opciones
      await elegir(page, 'filtro-anio', 'Todos los años')
      await expect(page).toHaveURL(/periodo=todos-/)
      await page.getByTestId('filtro-area').click()
      await expect(page.getByRole('option')).toHaveText(['Todas las áreas', ...areas])
      await page.keyboard.press('Escape')
      await expect(etiquetaCombo(page, 'filtro-area')).toHaveText('Calidad E2E')
    } finally {
      sql(`delete from nomina_departamentos where empresa_id='${empresa}' and nombre in ('Calidad E2E', 'Marketing E2E')`)
    }
  })

  test('el combo de seniority lista el catálogo de niveles', async ({ page }) => {
    await abrirDashboard(page)
    const catalogo = sql('select nombre from recruiting_niveles_seniority order by id').map((f) => f[0]!)
    expect(catalogo.length).toBeGreaterThan(0)
    await page.getByTestId('filtro-seniority').click()
    await expect(page.getByRole('option')).toHaveText(['Todos los seniorities', ...catalogo])
  })

  test('el dashboard de métricas no enlaza a «Actividad y avisos», que sigue para la revisión de duplicados', async ({
    page,
  }) => {
    await abrirDashboard(page)
    await expect(page.getByText('Actividad y avisos')).toHaveCount(0)
    await expect(page.getByTestId('enlace-actividad')).toHaveCount(0)
    await page.goto('/recruiting/dashboard/actividad')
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
    await sinManager(page)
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
    // solo las que tiene asignadas (otros specs de la corrida pueden haberle asignado más), aunque la empresa tenga más
    const externoId = sql(`select id from core_usuarios where email='${semilla().usuarios.externo.email}'`)[0]![0]!
    const asignadas = Number(
      sql(
        `select count(*) from recruiting_oportunidades where externo_id='${externoId}' and deleted_at is null and activo ` +
          `and to_char(fecha_creacion, 'YYYY-MM') = '${MES}'`,
      )[0]![0],
    )
    expect(asignadas).toBeGreaterThanOrEqual(1)
    expect(propias.cancelacion.busquedas_abiertas).toBe(asignadas)
    await coincideConLaApi(page, propias)
    await expect(page.getByTestId('dashboard-notas')).toContainText('tenés asignadas')
    // EXTERNOS no es administrador: ve el panel operativo, aunque entre por la URL vieja del Manager Dashboard
    await sinManager(page)
    await page.goto('/recruiting/dashboard/manager')
    await expect(page.getByRole('heading', { level: 1, name: 'Dashboard Recruiting' })).toBeVisible()
    await expect(page.getByTestId('vista-manager')).toHaveCount(0)
  })
})

test.describe('rol Administrador: Manager Dashboard', () => {
  test.use({ storageState: estadoDe('admin') })

  test('ve el dashboard completo en una pantalla: métricas, volumen, ingresos, evolución y usuarios externos', async ({ page }) => {
    // su Manager Dashboard fue reemplazado: el ítem y la URL vieja abren este dashboard
    for (const ruta of ['/recruiting/dashboard/manager', '/recruiting/dashboard']) {
      await page.goto(ruta)
      await expect(page).toHaveURL(/\/v2\/recruiting\/dashboard/)
    }
    await page.goto('/recruiting/dashboard?periodo=' + ANIO)
    // el Manager Dashboard es otra pantalla: su título, su etiqueta y sus secciones, no el panel operativo
    await expect(page.getByRole('heading', { level: 1, name: 'Manager Dashboard' })).toBeVisible()
    await expect(page.getByTestId('dashboard-tipo')).toHaveText('Gestión')
    await expect(page.getByTestId('vista-manager')).toBeVisible()
    await expect(page.getByTestId('vista-operativa')).toHaveCount(0)
    for (const panel of [
      'panel-volumen',
      'panel-ingresos',
      'panel-evolucion-cierre',
      'panel-evolucion-embudo',
      'panel-externos',
      'panel-embudo',
      'panel-cancelacion',
    ]) {
      await expect(page.getByTestId(panel)).toBeVisible()
    }
    await expect(page.getByRole('tablist')).toHaveCount(0)
    const api = await page.request.get(`/api/v1/recruiting/dashboard/metricas?periodo=${ANIO}`)
    expect(api.status()).toBe(200)
    const cuerpo = (await api.json()) as {
      cancelacion: { busquedas_abiertas: number }
      gerencial: { volumen: { mes: string }[]; ingresos: { ingresos: number }[] } | null
    }
    expect(cuerpo.gerencial?.volumen.length).toBe(HOY.getMonth() + 1)
    // los indicadores ejecutivos son los números de la API
    await expect(page.getByTestId('kpi-busquedas-abiertas-valor')).toHaveText(String(cuerpo.cancelacion.busquedas_abiertas))
    const ingresos = cuerpo.gerencial!.ingresos.reduce((total, m) => total + m.ingresos, 0)
    await expect(page.getByTestId('kpi-ingresos-valor')).toHaveText(String(ingresos))
    expect((await page.request.get('/api/v1/recruiting/manager-dashboard')).status()).toBe(200)
    await expect(page.getByTestId('cancelacion-nota-externos')).toContainText('no necesariamente representa un fallo')
    await page.screenshot({ path: path.join(CAPTURAS, 'admin-completo.png'), fullPage: true })
    // sin desbordes horizontales en los anchos de escritorio
    for (const ancho of [1280, 1920]) {
      await page.setViewportSize({ width: ancho, height: 900 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
      await page.screenshot({ path: path.join(CAPTURAS, `admin-${ancho}.png`), fullPage: true })
    }
  })
})
