import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { crearPdf, textoCv } from '../archivos'
import { type Credencial, estadoDe, expect, ingresar, test } from '../fixtures'
import { FILAS, esperarGrilla } from '../helpers'
import { sql } from '../stack'

/**
 * Auditoría funcional por perfil (2026-11-25): los dos grupos que usan Recluit, RECLUTADOR y EXTERNOS, trabajando de punta
 * a punta por la interfaz y alternando sesiones. Completa lo que el resto de la suite ya cubre con el grupo «Recruiters
 * E2E» (grilla, carga de CV, pipeline completo, Blacklist, Parámetros de administrador):
 *   - un grupo con el nombre real «RECLUTADOR» (con Parámetros) y un EXTERNO con Búsquedas y Pipeline;
 *   - el circuito cruzado: el reclutador crea y asigna la búsqueda, el externo presenta candidatos, el reclutador los
 *     mueve y el externo ve el avance;
 *   - cierre de sesión y cambio de usuario sin restos del anterior;
 *   - coherencia de los indicadores del Dashboard con los datos creados, y el Manager Dashboard (administrador).
 * La API de administración solo prepara usuarios y permisos, y lee lo persistido; ninguna acción probada se simula.
 * Datos ficticios con el prefijo QA_RECLUIT_20261125_<corrida>; la base E2E vive en tmpfs y se borra al bajar el stack.
 */
test.describe.configure({ mode: 'serial' })
test.use({ storageState: { cookies: [], origins: [] } })

const S = Date.now().toString(36)
const PREFIJO = `QA_RECLUIT_20261125_${S}`
const SKILL = `QaRecluit${S}`
const CLIENTE = `Cliente ${PREFIJO}`
const TITULO = `Busqueda ${PREFIJO}`
const OTRA = `Otra ${PREFIJO}`
const CLAVE_QA = `Qa-Recluit-${S}-2026!` // ficticia, solo existe en la base E2E de esta corrida

const reclutador: Credencial = { email: `qa.reclutador.${S}@example.com`, password: CLAVE_QA, estado: 'RECLUTADOR' }
const externo: Credencial = { email: `qa.externo.${S}@example.com`, password: CLAVE_QA, estado: 'EXTERNOS' }
const NOMBRE_RECLUTADOR = 'Rocio QaReclutador'
const NOMBRE_EXTERNO = 'Ernesto QaExterno'

const cand = {
  manual: { nombre: 'Marta', apellido: `${PREFIJO}_Manual`, email: `marta.manual.${S}@example.com` },
  cvExterno: { nombre: 'Esteban', apellido: `Cv${S}`, email: `esteban.cv.${S}@example.com` },
  altaExterno: { nombre: 'Elena', apellido: `${PREFIJO}_Alta`, email: `elena.alta.${S}@example.com` },
}
const completo = (c: { nombre: string; apellido: string }) => `${c.nombre} ${c.apellido}`

let admin: ClienteApi
let empresaId = ''
let busquedaId = ''
let otraId = ''
let grupoExternos = ''
let permisosExternosOriginales: string[] = []
const kpiInicial: Record<string, number> = {}

const permisos = (...m: string[]) => ({ permisos: m.map((modulo) => ({ modulo, tiene_acceso: true })) })
const toast = (page: Page) => page.getByTestId('toast')

async function cerrarSesion(page: Page, nombre: string): Promise<void> {
  await page.goto('/v2/recruiting/candidatos')
  await page.getByRole('button', { name: new RegExp(nombre.split(' ')[0]!) }).first().click()
  await page.getByRole('menuitem', { name: 'Cerrar Sesión' }).click()
  await expect(page).toHaveURL(/\/login/)
}

async function kpis(page: Page): Promise<Record<string, number>> {
  // los indicadores del día quedaron en «Actividad y avisos»; el Dashboard es el de métricas
  await page.goto('/recruiting/dashboard/actividad')
  const leer = async (clave: string) => Number((await page.getByTestId(`kpi-${clave}-valor`).innerText()).trim())
  return {
    busquedas_activas: await leer('busquedas_activas'),
    total_candidatos: await leer('total_candidatos'),
    postulaciones_en_proceso: await leer('postulaciones_en_proceso'),
  }
}

async function abrirBusqueda(page: Page, id: string): Promise<void> {
  await page.goto(`/recruiting/oportunidades/${id}`)
  await expect(page.getByTestId('busqueda-titulo')).toBeVisible()
}

const enBase = (consulta: string) => sql(consulta)[0]?.[0] ?? ''

test.beforeAll(async () => {
  admin = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
  // Grupo con el nombre real «RECLUTADOR» y todos los ítems de Recruiting
  const existente = (await admin.get<{ grupos: { id: string; nombre: string }[] }>('/permisos/grupos')).grupos.find((x) => x.nombre === 'RECLUTADOR')
  const g = existente ?? (await admin.post<{ id: string }>('/permisos/grupos', { nombre: 'RECLUTADOR', descripcion: `QA ${PREFIJO}` }))
  await admin.put(
    `/permisos/grupos/${g.id}/permisos`,
    permisos('recruiting', 'recruiting.dashboard', 'recruiting.candidatos', 'recruiting.oportunidades', 'recruiting.gestion_busquedas', 'recruiting.parametros', 'recruiting.blacklist'),
  )
  // EXTERNOS (ya existe en la semilla, solo con Candidatos): la configuración de trabajo real suma Dashboard, Búsquedas y Pipeline
  const { grupos } = await admin.get<{ grupos: { id: string; nombre: string }[] }>('/permisos/grupos')
  grupoExternos = grupos.find((x) => x.nombre === 'EXTERNOS')!.id
  permisosExternosOriginales = sql(
    `select modulo from core_permisos_modulo where grupo_id='${grupoExternos}' and tiene_acceso and deleted_at is null order by modulo`,
  ).map((f) => f[0]!)
  await admin.put(
    `/permisos/grupos/${grupoExternos}/permisos`,
    permisos('recruiting', 'recruiting.dashboard', 'recruiting.candidatos', 'recruiting.oportunidades', 'recruiting.gestion_busquedas'),
  )
  const [nr, ar] = NOMBRE_RECLUTADOR.split(' ')
  const [ne, ae] = NOMBRE_EXTERNO.split(' ')
  await admin.post('/usuarios', { email: reclutador.email, nombre: nr, apellido: ar, password: CLAVE_QA, rol: 'usuario', grupo_ids: [g.id] })
  await admin.post('/usuarios', { email: externo.email, nombre: ne, apellido: ae, password: CLAVE_QA, rol: 'usuario', grupo_ids: [grupoExternos] })
})

test.afterAll(async () => {
  await admin.put(`/permisos/grupos/${grupoExternos}/permisos`, permisos(...permisosExternosOriginales))
})

// =====================================================================================================================
// 1. RECLUTADOR
// =====================================================================================================================

test.describe('1. RECLUTADOR', () => {
  test('ingresa por el login, ve el menú completo de Recruiting y el Dashboard con indicadores coherentes', async ({ page }) => {
    await ingresar(page, reclutador)
    await page.goto('/v2/recruiting/candidatos')
    await esperarGrilla(page)
    const menu = page.locator('aside')
    for (const item of ['Dashboard Recruiting', 'Candidatos', 'Búsquedas', 'Pipeline', 'Parámetros', 'Blacklist']) {
      await expect(menu.locator('a', { hasText: item }).first(), `menú: ${item}`).toBeAttached()
    }
    const valores = await kpis(page)
    Object.assign(kpiInicial, valores)
    empresaId = enBase(`select empresa_id from core_usuario_empresa ue join core_usuarios u on u.id=ue.usuario_id where u.email='${reclutador.email}'`)
    // RECLUTADOR ve todos los candidatos y búsquedas de la empresa (sin bajas ni bloqueados)
    expect(valores.total_candidatos).toBe(
      Number(enBase(`select count(*) from recruiting_candidatos where empresa_id='${empresaId}' and activo and deleted_at is null and not is_blacklist`)),
    )
    expect(valores.busquedas_activas).toBe(
      Number(enBase(`select count(*) from recruiting_oportunidades where empresa_id='${empresaId}' and activo and estado in ('Abierta','Pre-ingreso')`)),
    )
    // Enlace del indicador de candidatos a la grilla
    await page.getByTestId('kpi-total_candidatos').click()
    await expect(page).toHaveURL(/\/recruiting\/candidatos/)
  })

  test('crea una búsqueda, la encuentra en el listado, la edita y la asigna al EXTERNO', async ({ page }) => {
    await ingresar(page, reclutador)
    for (const titulo of [TITULO, OTRA]) {
      await page.goto('/recruiting/oportunidades')
      await page.getByTestId('nueva-busqueda').click()
      await page.locator('#titulo').fill(titulo)
      await page.locator('#cliente').fill(CLIENTE)
      await page.locator('#skills').fill(SKILL)
      await page.locator('#skills').press('Enter')
      await page.getByTestId('guardar').click()
      await expect(page.getByText('Oportunidad creada exitosamente.')).toBeVisible()
      // la pantalla vuelve sola al listado a los 900 ms: hay que esperarlo, o ese redirect pisa la navegación siguiente
      await page.waitForURL(/\/v2\/recruiting\/oportunidades$/)
    }
    busquedaId = enBase(`select id from recruiting_oportunidades where titulo='${TITULO}'`)
    otraId = enBase(`select id from recruiting_oportunidades where titulo='${OTRA}'`)
    expect(busquedaId).not.toBe('')

    // Listado: búsqueda por texto y apertura
    await page.goto(`/recruiting/oportunidades?busqueda=${encodeURIComponent(PREFIJO)}`)
    await expect(page.getByTestId('fila-busqueda')).toHaveCount(2)
    await page.getByTestId('fila-busqueda').filter({ hasText: TITULO }).getByTestId('enlace-busqueda').click()
    await expect(page.getByTestId('busqueda-titulo')).toHaveText(TITULO)

    // Edición (descripción) con persistencia tras recargar
    await page.getByTestId('editar').click()
    await page.getByTestId('descripcion-editar').fill(`Descripcion ${PREFIJO}`)
    await page.getByTestId('guardar-cambios').click()
    await expect(toast(page)).toBeVisible()
    await page.reload()
    await expect(page.getByTestId('descripcion-busqueda')).toContainText(`Descripcion ${PREFIJO}`)

    // Asignación del usuario externo (RECLUTADOR administra externos)
    const externoId = enBase(`select id from core_usuarios where email='${externo.email}'`)
    await page.locator('#btn-gestionar-externo').click()
    await page.locator('#select-externo').selectOption(externoId)
    await page.locator('#btn-guardar-externo').click()
    await expect(toast(page)).toHaveText('Usuario externo asignado correctamente.')
    await page.reload()
    await expect(page.locator('#externo-asignado-nombre')).toContainText(externo.email)
    expect(enBase(`select externo_id from recruiting_oportunidades where id='${busquedaId}'`)).toBe(externoId)
  })

  test('alta manual de candidato, aparece en la grilla y su ficha muestra los datos', async ({ page }) => {
    await ingresar(page, reclutador)
    await page.goto('/v2/recruiting/candidatos')
    await page.getByTestId('nuevo-candidato').click()
    const c = cand.manual
    await page.locator('#nombre').fill(c.nombre)
    await page.locator('#apellido').fill(c.apellido)
    await page.locator('#email').fill(c.email)
    await page.locator('#telefono').fill('3515550199')
    await page.locator('#seniority').click()
    await page.getByRole('option', { name: 'Senior', exact: true }).click()
    await page.locator('#skills').fill(SKILL)
    await page.locator('#skills').press('Enter')
    await page.getByTestId('guardar').click()
    await expect(page.getByText('Candidato guardado exitosamente.')).toBeVisible()

    await page.goto(`/recruiting/candidatos?busqueda=${c.email}`)
    await esperarGrilla(page)
    await expect(page.locator(FILAS)).toHaveCount(1)
    await page.reload()
    await esperarGrilla(page)
    await expect(page.locator(FILAS)).toHaveCount(1) // no se duplica al recargar
    await page.locator(FILAS).first().getByTestId('accion-ver').click()
    await expect(page.getByTestId('detalle-nombre')).toHaveText(completo(c))
    await expect(page.getByTestId('detalle-skills')).toContainText(SKILL)
    expect(enBase(`select count(*) from recruiting_candidatos where lower(email)='${c.email}'`)).toBe('1')
  })

  test('Smart Matching sugiere al candidato, lo postula y no lo duplica', async ({ page }) => {
    await ingresar(page, reclutador)
    await abrirBusqueda(page, busquedaId)
    const sugerido = page.getByTestId('tabla-sugeridos').locator('tr', { hasText: completo(cand.manual) })
    await expect(sugerido).toHaveCount(1)
    await expect(sugerido.getByTestId('porcentaje-match')).toContainText('100')
    page.on('dialog', (d) => void d.accept())
    await sugerido.getByTestId('postular').click()
    await expect(page.getByTestId('tabla-asignados')).toContainText(completo(cand.manual))
    await expect(page.getByTestId('tabla-sugeridos').locator('tr', { hasText: completo(cand.manual) })).toHaveCount(0)
    await page.reload()
    await expect(page.getByTestId('tabla-asignados').locator('tbody tr', { hasText: completo(cand.manual) })).toHaveCount(1)
  })

  test('Parámetros: el RECLUTADOR da de alta, edita y desactiva una skill propia de la corrida', async ({ page }) => {
    await ingresar(page, reclutador)
    await page.goto('/recruiting/parametros/skills')
    await expect(page.locator('table thead')).toBeVisible()
    const nombre = `Skill ${PREFIJO}`
    await page.getByRole('button', { name: 'Nuevo Skill' }).click()
    const dialogo = page.getByRole('dialog')
    await dialogo.getByPlaceholder('Ej: React, Python, Docker, etc.').fill(nombre)
    await dialogo.locator('button[type="submit"]').click()
    await expect(page.getByRole('status').filter({ hasText: 'Skill creado exitosamente.' })).toBeVisible()
    const fila = (t: string) => page.locator('table tbody tr', { hasText: t })
    await fila(nombre).getByRole('button', { name: 'Editar' }).click()
    await dialogo.getByPlaceholder('Ej: React, Python, Docker, etc.').fill(`${nombre} editado`)
    await dialogo.getByRole('button', { name: 'Guardar Cambios' }).click()
    await expect(fila(`${nombre} editado`)).toHaveCount(1)
    page.once('dialog', (d) => void d.accept())
    await fila(`${nombre} editado`).getByRole('button', { name: 'Desactivar' }).click()
    await expect(fila(`${nombre} editado`)).toContainText('Inactivo')
    // La pestaña de historial de cargas es de administradores
    await expect(page.getByRole('link', { name: /Historial de cargas/i })).toHaveCount(0)
  })

  test('cierra sesión: vuelve al login y una pantalla protegida ya no abre', async ({ page }) => {
    await ingresar(page, reclutador)
    await cerrarSesion(page, NOMBRE_RECLUTADOR)
    await page.goto('/v2/recruiting/candidatos')
    await expect(page).toHaveURL(/\/login/)
  })
})

// =====================================================================================================================
// 2. EXTERNOS
// =====================================================================================================================

test.describe('2. EXTERNOS', () => {
  test('ingresa, ve su menú y su Dashboard acotado a lo propio', async ({ page }) => {
    await ingresar(page, externo)
    await page.goto('/v2/recruiting/candidatos')
    await esperarGrilla(page)
    const menu = page.locator('aside')
    for (const item of ['Candidatos', 'Búsquedas', 'Pipeline']) await expect(menu.locator('a', { hasText: item }).first(), item).toBeAttached()
    await expect(menu.locator('a', { hasText: 'Parámetros' })).toHaveCount(0)
    // Sin acciones restringidas en la grilla
    await expect(page.getByTestId('nuevo-candidato')).toBeVisible()
    const v = await kpis(page)
    expect(v.busquedas_activas).toBe(1) // solo la búsqueda asignada
    expect(v.total_candidatos).toBe(0) // todavía no cargó candidatos
    await expect(page.getByText('CV duplicados', { exact: false })).toHaveCount(0)
  })

  test('Búsquedas: ve solo la asignada; en la ficha no ve líder, tipo ni Smart Matching, y el candidato del reclutador es anónimo', async ({ page, monitor }) => {
    // Esperado: abrir una búsqueda no asignada responde 403 y la pantalla vuelve al listado con el aviso
    monitor.permitir(/^403 GET \/api\/v1\/recruiting\/oportunidades\/[0-9a-f-]+$/)
    await ingresar(page, externo)
    await page.goto(`/recruiting/oportunidades?busqueda=${encodeURIComponent(PREFIJO)}`)
    await expect(page.getByTestId('fila-busqueda')).toHaveCount(1)
    await expect(page.getByTestId('fila-busqueda')).toContainText(TITULO)
    await expect(page.getByTestId('nueva-busqueda')).toHaveCount(0)
    await page.getByTestId('enlace-busqueda').first().click()
    await expect(page.getByTestId('busqueda-titulo')).toHaveText(TITULO)
    await expect(page.getByText('Líder / Hiring Manager')).toHaveCount(0)
    await expect(page.getByTestId('tabla-sugeridos')).toHaveCount(0)
    await expect(page.getByTestId('editar')).toHaveCount(0) // EXTERNOS solo consulta la búsqueda (no la edita)
    const anonimo = page.getByTestId('candidato-anonimo-texto')
    await expect(anonimo).toHaveCount(1)
    await expect(anonimo).toContainText('Candidato Anonimo')
    await expect(page.getByTestId('tabla-asignados')).not.toContainText(cand.manual.email)
    // La búsqueda no asignada no se abre
    await page.goto(`/recruiting/oportunidades/${otraId}`)
    await expect(page).toHaveURL(/\/recruiting\/oportunidades(\?|$)/)
  })

  test('carga un CV desde la búsqueda asignada: el candidato queda asociado y visible para él', async ({ page }) => {
    await ingresar(page, externo)
    await abrirBusqueda(page, busquedaId)
    const c = cand.cvExterno
    await page.getByTestId('input-cargar-cv-busqueda').setInputFiles({
      name: `cv-${S}.pdf`,
      mimeType: 'application/pdf',
      buffer: crearPdf(textoCv({ ...c, telefono: '+5493515550177', skills: [SKILL] })),
    })
    await expect(toast(page)).toBeVisible({ timeout: 30_000 })
    await expect(toast(page)).not.toHaveClass(/red/)
    const filaCv = page.getByTestId('tabla-asignados').locator('tbody tr', { hasText: c.email })
    await expect(filaCv).toHaveCount(1)
    await expect(filaCv.getByRole('link', { name: 'Ver Ficha' })).toBeVisible()
    expect(enBase(`select count(*) from "recruiting_gestionBusqueda" g join recruiting_candidatos c on c.id=g.candidato_id where g.oportunidad_id='${busquedaId}' and lower(c.email)='${c.email}' and g.deleted_at is null`)).toBe('1')
    // Su ficha se abre (la cargó él)
    await filaCv.getByRole('link', { name: 'Ver Ficha' }).click()
    await expect(page.getByTestId('detalle-nombre')).toBeVisible()
  })

  test('alta manual desde la búsqueda asignada: vuelve a la búsqueda con el candidato asociado', async ({ page }) => {
    await ingresar(page, externo)
    await abrirBusqueda(page, busquedaId)
    await page.getByTestId('nuevo-candidato-busqueda').click()
    const c = cand.altaExterno
    await page.locator('#nombre').fill(c.nombre)
    await page.locator('#apellido').fill(c.apellido)
    await page.locator('#email').fill(c.email)
    await page.locator('#telefono').fill('3515550188')
    await page.getByTestId('guardar').click()
    await expect(page.getByText('Candidato guardado exitosamente.')).toBeVisible()
    await expect(page).toHaveURL(new RegExp(`/recruiting/oportunidades/${busquedaId}`), { timeout: 15_000 })
    await expect(page.getByTestId('tabla-asignados')).toContainText(completo(c))
    await expect(page.getByTestId('candidato-anonimo-texto')).toHaveCount(1) // sigue anónimo solo el del reclutador
  })

  test('Pipeline: ve la tabla de su búsqueda sin poder mover ni descartar, y los ajenos anónimos', async ({ page }) => {
    await ingresar(page, externo)
    await page.goto(`/recruiting/oportunidades/${busquedaId}/pipeline`)
    await expect(page.getByTestId('pipeline-titulo')).toHaveText(TITULO)
    const filas = page.getByTestId('fila-candidato')
    await expect(filas).toHaveCount(3)
    await expect(page.getByTestId('tabla-pipeline')).toContainText('Candidato Anonimo')
    for (const boton of await page.getByTestId('mover-etapa').all()) await expect(boton).toBeDisabled()
    for (const boton of await page.getByTestId('descartar').all()) await expect(boton).toBeDisabled()
    // Vista global: solo su búsqueda
    await page.goto('/recruiting/gestion-busquedas')
    const global = page.locator('[data-testid="tabla-pipeline-global"] tbody tr')
    await expect(global.filter({ hasText: TITULO })).toHaveCount(1)
    await expect(global.filter({ hasText: OTRA })).toHaveCount(0)
  })

  test('cierra sesión y entra el RECLUTADOR: no quedan datos del externo en pantalla', async ({ page }) => {
    await ingresar(page, externo)
    await cerrarSesion(page, NOMBRE_EXTERNO)
    await ingresar(page, reclutador)
    await page.goto('/v2/recruiting/candidatos')
    await esperarGrilla(page)
    const cabecera = page.locator('header')
    await expect(cabecera).toContainText('Rocio')
    await expect(cabecera).not.toContainText('Ernesto')
    await expect(page.locator('body')).not.toContainText(externo.email)
  })
})

// =====================================================================================================================
// 3. Circuito cruzado y consistencia
// =====================================================================================================================

test.describe('3. circuito entre usuarios y consistencia', () => {
  test('el RECLUTADOR ve lo que presentó el externo, con quién lo presentó, y lo avanza en el Pipeline', async ({ page }) => {
    await ingresar(page, reclutador)
    await abrirBusqueda(page, busquedaId)
    const asignados = page.getByTestId('tabla-asignados')
    for (const c of [cand.manual, cand.cvExterno, cand.altaExterno]) await expect(asignados).toContainText(c.email)
    await expect(page.getByTestId('candidato-anonimo-texto')).toHaveCount(0)

    await page.goto(`/recruiting/oportunidades/${busquedaId}/pipeline`)
    const fila = page.getByTestId('fila-candidato').filter({ hasText: completo(cand.altaExterno) })
    await fila.getByTestId('mover-etapa').click()
    const modal = page.getByTestId('modal-mover')
    await modal.getByTestId('nueva-etapa').selectOption('Screening')
    await modal.getByTestId('confirmar-avance').click()
    await expect(toast(page)).toHaveText(`Se movió a ${completo(cand.altaExterno)} a la etapa 'Screening'.`)
    await page.reload()
    await expect(page.getByTestId('fila-candidato').filter({ hasText: completo(cand.altaExterno) }).getByTestId('etapa-actual')).toHaveText('Screening')
  })

  test('el EXTERNO ve el avance que hizo el reclutador sobre su candidato', async ({ page }) => {
    await ingresar(page, externo)
    await page.goto(`/recruiting/oportunidades/${busquedaId}/pipeline`)
    await expect(page.getByTestId('fila-candidato').filter({ hasText: completo(cand.altaExterno) }).getByTestId('etapa-actual')).toHaveText('Screening')
  })

  test('Dashboard del RECLUTADOR: los indicadores suben con lo creado en la corrida', async ({ page }) => {
    await ingresar(page, reclutador)
    const v = await kpis(page)
    expect(v.busquedas_activas - kpiInicial.busquedas_activas!).toBe(2) // TITULO y OTRA
    expect(v.total_candidatos - kpiInicial.total_candidatos!).toBe(3) // manual + 2 del externo
    expect(v.postulaciones_en_proceso).toBe(
      Number(enBase(`select count(*) from "recruiting_gestionBusqueda" g join recruiting_candidatos c on c.id=g.candidato_id where g.empresa_id='${empresaId}' and g.activo and g.deleted_at is null and c.deleted_at is null and not c.is_blacklist and g.estado='En proceso'`)),
    )
  })

  test('Dashboard del EXTERNO: cuenta sus dos candidatos y su búsqueda', async ({ page }) => {
    await ingresar(page, externo)
    const v = await kpis(page)
    expect(v.busquedas_activas).toBe(1)
    expect(v.total_candidatos).toBe(2)
  })
})

test.describe('4. ADMINISTRADOR: Dashboard completo (reemplaza al Manager Dashboard)', () => {
  test.use({ storageState: estadoDe('admin') })

  test('el Dashboard muestra al externo de la corrida en «Usuarios externos»', async ({ page }) => {
    await page.goto('/recruiting/dashboard')
    await expect(page).toHaveURL(/\/v2\/recruiting\/dashboard/)
    await expect(page.getByTestId('panel-externos')).toContainText('Ernesto', { timeout: 20_000 })
  })
})
