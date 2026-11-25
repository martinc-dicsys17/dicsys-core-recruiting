import { execFileSync } from 'node:child_process'

import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { type Credencial, estadoDe, expect, ingresar, test } from '../fixtures'
import { COMPOSE, RAIZ, URL_BACKEND, sql } from '../stack'

/**
 * Correcciones del 2026-11-25:
 *  1. Disponibilidad y Observaciones del alta de candidatos se guardan (revisión 0010): viajan en el alta, persisten en
 *     la base, se ven en la ficha, sobreviven a una recarga y a un reinicio del backend, y la edición las recupera y
 *     las cambia. Sin tocarlas, el alta guarda «Inmediata» y sin observaciones.
 *  2. El grupo EXTERNOS consulta su búsqueda asignada pero no la edita (ni por el botón, ni por /editar ni por
 *     ?edit=true); RECLUTADOR y el administrador siguen editando descripción y skills deseadas.
 * La API de administración solo prepara usuarios, permisos y la búsqueda asignada, y lee lo persistido.
 */
test.describe.configure({ mode: 'serial' })

const S = Date.now().toString(36)
const PREFIJO = `QA_RECLUIT_20261125_${S}`
const CLAVE_QA = `Qa-Recluit-${S}-2026!` // ficticia, solo existe en la base E2E de esta corrida
const reclutador: Credencial = { email: `qa.reclu18.${S}@example.com`, password: CLAVE_QA, estado: 'RECLUTADOR' }
const externo: Credencial = { email: `qa.exter18.${S}@example.com`, password: CLAVE_QA, estado: 'EXTERNOS' }

let admin: ClienteApi
let grupoExternos = ''
let permisosExternosOriginales: string[] = []
let busquedaId = ''
let candidatoId = ''

const permisos = (...m: string[]) => ({ permisos: m.map((modulo) => ({ modulo, tiene_acceso: true })) })
const enBase = (consulta: string) => sql(consulta)[0] ?? []
const observacionesFicha = (page: Page) => page.locator('label', { hasText: /^Observaciones$/ }).locator('xpath=following-sibling::textarea[1]')

test.beforeAll(async () => {
  admin = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
  const { grupos } = await admin.get<{ grupos: { id: string; nombre: string }[] }>('/permisos/grupos')
  const existente = grupos.find((g) => g.nombre === 'RECLUTADOR')
  const gReclutador = existente ?? (await admin.post<{ id: string }>('/permisos/grupos', { nombre: 'RECLUTADOR', descripcion: `QA ${PREFIJO}` }))
  await admin.put(
    `/permisos/grupos/${gReclutador.id}/permisos`,
    permisos('recruiting', 'recruiting.dashboard', 'recruiting.candidatos', 'recruiting.oportunidades', 'recruiting.gestion_busquedas', 'recruiting.parametros'),
  )
  grupoExternos = grupos.find((g) => g.nombre === 'EXTERNOS')!.id
  permisosExternosOriginales = sql(
    `select modulo from core_permisos_modulo where grupo_id='${grupoExternos}' and tiene_acceso and deleted_at is null order by modulo`,
  ).map((f) => f[0]!)
  await admin.put(`/permisos/grupos/${grupoExternos}/permisos`, permisos('recruiting', 'recruiting.candidatos', 'recruiting.oportunidades', 'recruiting.gestion_busquedas'))
  await admin.post('/usuarios', { email: reclutador.email, nombre: 'Romina', apellido: 'QaReclu', password: CLAVE_QA, rol: 'usuario', grupo_ids: [gReclutador.id] })
  const ext = await admin.post<{ id: string }>('/usuarios', { email: externo.email, nombre: 'Elias', apellido: 'QaExter', password: CLAVE_QA, rol: 'usuario', grupo_ids: [grupoExternos] })

  const b = await admin.post<{ id: string }>('/recruiting/oportunidades', {
    cliente: `Cliente ${PREFIJO}`, titulo: `Busqueda ${PREFIJO}`, estado: 'Abierta', descripcion: 'Descripcion original', skills: ['Python'], skills_deseadas: ['Docker'],
  })
  busquedaId = b.id
  const externoId = ext?.id ?? sql(`select id from core_usuarios where email='${externo.email}'`)[0]![0]!
  await admin.put(`/recruiting/oportunidades/${busquedaId}/externo`, { externo_id: externoId })
})

test.afterAll(async () => {
  await admin.put(`/permisos/grupos/${grupoExternos}/permisos`, permisos(...permisosExternosOriginales))
})

// =====================================================================================================================
// 1. Disponibilidad y Observaciones
// =====================================================================================================================

test.describe('1. Disponibilidad y Observaciones del candidato', () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test('alta con ambos campos: viajan, se guardan, se ven en la ficha y siguen al recargar', async ({ page, monitor }) => {
    await ingresar(page, reclutador)
    await page.goto('/recruiting/candidatos/nuevo')
    const email = `disp.obs.${S}@example.com`
    await page.locator('#nombre').fill('Dalia')
    await page.locator('#apellido').fill(`${PREFIJO}_Disp`)
    await page.locator('#email').fill(email)
    await page.locator('#telefono').fill('3515550111')
    await page.locator('#disponibilidad').click()
    await page.getByRole('option', { name: '1 mes', exact: true }).click()
    await page.locator('#observaciones').fill('Prefiere trabajo remoto; contactar por la tarde')
    await page.getByTestId('guardar').click()
    await expect(page.getByText('Candidato guardado exitosamente.')).toBeVisible()

    const alta = monitor.mutacionesDe(/POST \/api\/v1\/recruiting\/candidatos$/)
    expect(alta).toHaveLength(1)
    expect(JSON.parse(alta[0]!.cuerpo!)).toMatchObject({ disponibilidad: '1 mes', observaciones: 'Prefiere trabajo remoto; contactar por la tarde' })
    const [id, disponibilidad, observaciones] = enBase(`select id, disponibilidad, observaciones from recruiting_candidatos where email='${email}'`)
    expect([disponibilidad, observaciones]).toEqual(['1 mes', 'Prefiere trabajo remoto; contactar por la tarde'])
    candidatoId = id!

    await page.goto(`/recruiting/candidatos/${candidatoId}`)
    await expect(page.getByTestId('detalle-disponibilidad')).toHaveValue('1 mes')
    await expect(observacionesFicha(page)).toHaveValue('Prefiere trabajo remoto; contactar por la tarde')
    await page.reload()
    await expect(page.getByTestId('detalle-disponibilidad')).toHaveValue('1 mes')
    await expect(observacionesFicha(page)).toHaveValue('Prefiere trabajo remoto; contactar por la tarde')
  })

  test('siguen en la ficha después de reiniciar el backend (la base es la que los guarda)', async ({ page }) => {
    execFileSync('docker', [...COMPOSE, 'restart', 'e2e-backend'], { cwd: RAIZ, stdio: 'pipe', timeout: 120_000 })
    await expect.poll(async () => (await fetch(`${URL_BACKEND}/health`).catch(() => null))?.status ?? 0, { timeout: 90_000 }).toBe(200)
    await ingresar(page, reclutador)
    await page.goto(`/recruiting/candidatos/${candidatoId}`)
    await expect(page.getByTestId('detalle-disponibilidad')).toHaveValue('1 mes')
    await expect(observacionesFicha(page)).toHaveValue('Prefiere trabajo remoto; contactar por la tarde')
  })

  test('la edición los recupera, los cambia y los persiste', async ({ page, monitor }) => {
    await ingresar(page, reclutador)
    await page.goto(`/recruiting/candidatos/${candidatoId}`)
    await page.getByTestId('editar').click()
    const disponibilidad = page.locator('select[name="disponibilidad"]')
    const observaciones = page.locator('textarea[name="observaciones"]')
    await expect(disponibilidad).toHaveValue('1 mes')
    await expect(observaciones).toHaveValue('Prefiere trabajo remoto; contactar por la tarde')
    await disponibilidad.selectOption('A convenir')
    await observaciones.fill('Disponible desde marzo')
    await page.getByTestId('guardar').click()
    // La edición guarda por la ruta de Flask (PUT /recruiting/candidatos/<id>), que reenvía el cuerpo a la API
    await expect.poll(() => monitor.mutacionesDe(/PUT \/recruiting\/candidatos\/[0-9a-f-]+$/).length).toBe(1)
    const enviado = JSON.parse(monitor.mutacionesDe(/PUT \/recruiting\/candidatos\/[0-9a-f-]+$/)[0]!.cuerpo!) as Record<string, unknown>
    expect(enviado).toMatchObject({ disponibilidad: 'A convenir', observaciones: 'Disponible desde marzo' })
    await expect.poll(() => enBase(`select disponibilidad, observaciones from recruiting_candidatos where id='${candidatoId}'`)).toEqual(['A convenir', 'Disponible desde marzo'])
    await page.goto(`/recruiting/candidatos/${candidatoId}`)
    await expect(page.getByTestId('detalle-disponibilidad')).toHaveValue('A convenir')
    await expect(observacionesFicha(page)).toHaveValue('Disponible desde marzo')
  })

  test('la edición vacía las observaciones (la disponibilidad es un combo: siempre conserva una opción)', async ({ page, monitor }) => {
    await ingresar(page, reclutador)
    await page.goto(`/recruiting/candidatos/${candidatoId}`)
    await page.getByTestId('editar').click()
    const observaciones = page.locator('textarea[name="observaciones"]')
    await expect(observaciones).toHaveValue('Disponible desde marzo')
    await page.locator('select[name="disponibilidad"]').selectOption('Inmediata')
    await observaciones.fill('')
    await page.getByTestId('guardar').click()
    await expect.poll(() => monitor.mutacionesDe(/PUT \/recruiting\/candidatos\/[0-9a-f-]+$/).length).toBe(1)
    const enviado = JSON.parse(monitor.mutacionesDe(/PUT \/recruiting\/candidatos\/[0-9a-f-]+$/)[0]!.cuerpo!) as Record<string, unknown>
    expect(enviado).toMatchObject({ disponibilidad: 'Inmediata', observaciones: null })
    await expect
      .poll(() => enBase(`select disponibilidad, coalesce(observaciones, '<null>') from recruiting_candidatos where id='${candidatoId}'`))
      .toEqual(['Inmediata', '<null>'])
    await page.goto(`/recruiting/candidatos/${candidatoId}`)
    await page.reload()
    await expect(page.getByTestId('detalle-disponibilidad')).toHaveValue('Inmediata')
    await expect(observacionesFicha(page)).toHaveValue('')
  })

  test('alta sin tocarlos: guarda «Inmediata» y sin observaciones, y la ficha los muestra así', async ({ page }) => {
    await ingresar(page, reclutador)
    await page.goto('/recruiting/candidatos/nuevo')
    const email = `sin.disp.${S}@example.com`
    await page.locator('#nombre').fill('Simon')
    await page.locator('#apellido').fill(`${PREFIJO}_Sin`)
    await page.locator('#email').fill(email)
    await page.locator('#telefono').fill('3515550112')
    await page.getByTestId('guardar').click()
    await expect(page.getByText('Candidato guardado exitosamente.')).toBeVisible()
    const [id, disponibilidad, observaciones] = enBase(`select id, disponibilidad, coalesce(observaciones, '<null>') from recruiting_candidatos where email='${email}'`)
    expect([disponibilidad, observaciones]).toEqual(['Inmediata', '<null>'])
    await page.goto(`/recruiting/candidatos/${id}`)
    await expect(page.getByTestId('detalle-disponibilidad')).toHaveValue('Inmediata')
    await expect(observacionesFicha(page)).toHaveValue('')
  })
})

// =====================================================================================================================
// 2. Edición de búsquedas: EXTERNOS no edita; RECLUTADOR y administrador sí
// =====================================================================================================================

test.describe('2. EXTERNOS no edita su búsqueda asignada', () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test('ve la búsqueda y sus candidatos, sin «Editar» ni formulario (botón, /editar y ?edit=true)', async ({ page, monitor }) => {
    await ingresar(page, externo)
    await page.goto(`/recruiting/oportunidades?busqueda=${encodeURIComponent(PREFIJO)}`)
    await expect(page.getByTestId('fila-busqueda')).toHaveCount(1)
    // Listado: sin acciones que modifiquen la búsqueda
    const filaListado = page.getByTestId('fila-busqueda').first()
    await expect(filaListado.getByTestId('cancelar-busqueda')).toHaveCount(0)
    await expect(filaListado.getByTestId('asignar-externo')).toHaveCount(0)
    await page.getByTestId('enlace-busqueda').first().click()
    await expect(page.getByTestId('busqueda-titulo')).toHaveText(`Busqueda ${PREFIJO}`)
    await expect(page.getByTestId('descripcion-busqueda')).toContainText('Descripcion original')
    await expect(page.getByTestId('editar')).toHaveCount(0)
    await expect(page.getByTestId('guardar-cambios')).toHaveCount(0)
    // Sigue trabajando con candidatos: la tarjeta de asignados y la carga de CV de su búsqueda
    await expect(page.getByText('Candidatos Asignados a la Búsqueda')).toBeVisible()
    await expect(page.getByTestId('cargar-cv-busqueda')).toBeVisible()
    await expect(page.getByTestId('nuevo-candidato-busqueda')).toBeVisible()

    for (const url of [`/recruiting/oportunidades/${busquedaId}/editar`, `/v2/recruiting/oportunidades/${busquedaId}?edit=true`]) {
      await page.goto(url)
      await expect(page.getByTestId('busqueda-titulo')).toHaveText(`Busqueda ${PREFIJO}`)
      await expect(page.getByTestId('descripcion-busqueda')).toContainText('Descripcion original')
      await expect(page.getByTestId('descripcion-editar')).toHaveCount(0)
      await expect(page.getByTestId('selector-deseadas')).toHaveCount(0)
      await expect(page.getByTestId('guardar-cambios')).toHaveCount(0)
      await expect(page.getByText('Modo Edición')).toHaveCount(0)
    }
    expect(monitor.mutacionesDe(/PUT .*\/oportunidades\//)).toHaveLength(0)
    expect(enBase(`select descripcion, skills_deseadas::text from recruiting_oportunidades where id='${busquedaId}'`)).toEqual(['Descripcion original', '["Docker"]'])
  })

  test('el Pipeline de su búsqueda sigue disponible', async ({ page }) => {
    await ingresar(page, externo)
    await page.goto(`/recruiting/oportunidades/${busquedaId}/pipeline`)
    await expect(page.getByTestId('pipeline-titulo')).toHaveText(`Busqueda ${PREFIJO}`)
  })
})

async function editarComoInterno(page: Page, descripcion: string, deseada: string, monitor: { mutacionesDe: (p: RegExp) => unknown[] }): Promise<void> {
  await page.goto(`/recruiting/oportunidades/${busquedaId}`)
  await expect(page.getByTestId('editar')).toBeVisible()
  await page.getByTestId('editar').click()
  await page.getByTestId('descripcion-editar').fill(descripcion)
  const selector = page.getByTestId('selector-deseadas')
  await selector.locator('input').fill(deseada)
  await selector.locator('input').press('Enter')
  await page.getByTestId('guardar-cambios').click()
  await expect(page.getByTestId('toast')).toHaveText('Búsqueda actualizada correctamente.')
  expect(monitor.mutacionesDe(/PUT \/api\/v1\/recruiting\/oportunidades\//)).toHaveLength(1)
  await page.reload()
  await expect(page.getByTestId('descripcion-busqueda')).toContainText(descripcion)
  const [guardada, deseadas] = enBase(`select descripcion, skills_deseadas::text from recruiting_oportunidades where id='${busquedaId}'`)
  expect(guardada).toBe(descripcion)
  expect(deseadas).toContain(deseada)
}

test.describe('3. RECLUTADOR y administrador siguen editando', () => {
  test.describe('RECLUTADOR', () => {
    test.use({ storageState: { cookies: [], origins: [] } })

    test('ve «Editar», cambia descripción y skills deseadas, y persisten al recargar', async ({ page, monitor }) => {
      await ingresar(page, reclutador)
      await editarComoInterno(page, 'Descripcion del reclutador', 'Kubernetes', monitor)
    })

    test('/editar abre la ficha en modo edición', async ({ page }) => {
      await ingresar(page, reclutador)
      await page.goto(`/recruiting/oportunidades/${busquedaId}/editar`)
      await expect(page.getByText('Modo Edición')).toBeVisible()
      await expect(page.getByTestId('descripcion-editar')).toBeEnabled()
    })
  })

  test.describe('administrador', () => {
    test.use({ storageState: estadoDe('admin') })

    test('ve «Editar», cambia descripción y skills deseadas, y persisten al recargar', async ({ page, monitor }) => {
      await editarComoInterno(page, 'Descripcion del administrador', 'Terraform', monitor)
    })
  })
})
