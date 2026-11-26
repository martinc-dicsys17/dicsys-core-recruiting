import type { Browser, Page } from '@playwright/test'

import { estadoDe, expect, semilla, test } from '../fixtures'
import { GRUPO_CON_BLACKLIST, GRUPO_SIN_BLACKLIST } from '../semilla'

/**
 * Permiso propio de Blacklist («recruiting.blacklist»), integrado como Candidatos, Búsquedas, Pipeline y Parámetros:
 * ítem del registry → casilla en Configuración → Permisos → menú según el grupo → /recruiting/blacklist (Flask, con
 * permiso) → /v2/recruiting/blacklist (host Vue, con permiso) → GET /api/v1/recruiting/blacklist (backend, con permiso).
 *
 * Dos usuarios de la base E2E con grupos iguales salvo ese ítem: e2e_blacklist_con y e2e_blacklist_sin.
 */

/** href de cada ítem del menú de Recruiting que arma Flask con url_for (Pipeline usa la URL de la selección). */
const MENU = {
  Candidatos: '/recruiting/candidatos',
  Búsquedas: '/recruiting/oportunidades',
  Pipeline: '/recruiting/asignar-candidato',
  Parámetros: '/recruiting/parametros',
  Blacklist: '/recruiting/blacklist',
} as const
const enlace = (page: Page, href: string) => page.locator(`aside a[href="${href}"]`)
const CASILLA_BLACKLIST = 'input[name="permiso_recruiting.blacklist"]'

async function abrirMenuRecruiting(page: Page): Promise<void> {
  const r = await page.goto('/')
  expect(r?.status()).toBe(200)
  await page.locator('aside').getByText('Recruiting', { exact: true }).first().click()
}

async function esperarBlacklist(page: Page): Promise<void> {
  await expect(page).toHaveURL(/\/v2\/recruiting\/blacklist(\?|$)/)
  await expect(page.getByRole('heading', { name: 'Blacklist', exact: true })).toBeVisible()
  await expect(page.locator('.grilla-blacklist')).toBeVisible()
  await expect(page.locator('.grilla-blacklist .p-datatable-mask')).toHaveCount(0)
}

/** Candidatos, Búsquedas, Pipeline y Parámetros abren su pantalla Vue desde la URL del menú. */
async function lasDemasPantallasFuncionan(page: Page): Promise<void> {
  await page.goto(MENU.Candidatos)
  await expect(page).toHaveURL(/\/v2\/recruiting\/candidatos$/)
  await expect(page.getByTestId('indicador-registros')).toBeVisible()

  await page.goto(MENU.Búsquedas)
  await expect(page).toHaveURL(/\/v2\/recruiting\/oportunidades$/)
  await expect(page.getByRole('heading', { name: 'Búsquedas', exact: true })).toBeVisible()
  await expect(page.getByTestId('indicador-registros')).toBeVisible()

  await page.goto('/recruiting/gestion-busquedas')
  await expect(page.getByRole('heading', { level: 1, name: 'Pipeline' })).toBeVisible()
  await expect(page.getByTestId('tabla-pipeline-global')).toBeVisible()

  await page.goto(MENU.Parámetros)
  await expect(page).toHaveURL(/\/v2\/recruiting\/parametros$/)
  await expect(page.getByTestId('parametros-pestanas')).toBeVisible()
}

test.describe('usuario CON Blacklist (e2e_blacklist_con)', () => {
  test.use({ storageState: estadoDe('blacklistCon') })

  test('el menú de Recruiting ofrece las cinco pantallas y Blacklist una sola vez', async ({ page }) => {
    await abrirMenuRecruiting(page)
    for (const [nombre, href] of Object.entries(MENU)) {
      await expect(enlace(page, href), nombre).toHaveCount(1)
      await expect(enlace(page, href), nombre).toContainText(nombre)
    }
    await expect(page.locator('aside a', { hasText: /^\s*Blacklist\s*$/ })).toHaveCount(1)
    await expect(page.locator('aside a[href="/v2/recruiting/blacklist"]')).toHaveCount(0) // sin el acceso suelto de antes

    // Desde el menú abre la pantalla Vue; el menú de la SPA tampoco la duplica
    await enlace(page, MENU.Blacklist).click()
    await esperarBlacklist(page)
    await expect(page.locator('aside a', { hasText: 'Blacklist' })).toHaveCount(1)
  })

  test('acceso directo: /recruiting/blacklist redirige conservando los parámetros y /v2 abre', async ({ page }) => {
    await page.goto(`${MENU.Blacklist}?busqueda=Vetado`)
    await expect(page).toHaveURL(/\/v2\/recruiting\/blacklist\?busqueda=Vetado$/)
    await esperarBlacklist(page)

    const r = await page.goto('/v2/recruiting/blacklist')
    expect(r?.status()).toBe(200)
    await esperarBlacklist(page)
  })

  test('consulta el listado y los motivos en la API', async ({ page }) => {
    const listado = await page.request.get('/api/v1/recruiting/blacklist?pagina=1&por_pagina=10')
    expect(listado.status()).toBe(200)
    expect(await listado.json()).toHaveProperty('items')
    const motivos = await page.request.get('/api/v1/recruiting/blacklist/motivos')
    expect(motivos.status()).toBe(200)
    expect(((await motivos.json()) as unknown[]).length).toBeGreaterThan(0)
  })

  test('las demás pantallas de Recruiting siguen funcionando', async ({ page }) => {
    await lasDemasPantallasFuncionan(page)
  })
})

test.describe('usuario SIN Blacklist (e2e_blacklist_sin)', () => {
  test.use({ storageState: estadoDe('blacklistSin') })

  test('el menú ofrece Candidatos, Búsquedas, Pipeline y Parámetros, y no Blacklist', async ({ page }) => {
    await abrirMenuRecruiting(page)
    for (const nombre of ['Candidatos', 'Búsquedas', 'Pipeline', 'Parámetros'] as const) {
      await expect(enlace(page, MENU[nombre]), nombre).toHaveCount(1)
    }
    await expect(page.locator('aside a', { hasText: 'Blacklist' })).toHaveCount(0)
    // Tampoco en el menú de la SPA
    await page.goto(MENU.Candidatos)
    await expect(page.getByTestId('indicador-registros')).toBeVisible()
    await expect(page.locator('aside a', { hasText: 'Blacklist' })).toHaveCount(0)
  })

  test('aunque conozca la URL: /recruiting/blacklist, /v2/recruiting/blacklist y la API responden 403', async ({ page, monitor }) => {
    // Los 403 de las navegaciones de abajo son el resultado esperado (mismo criterio que 01-acceso-y-navegacion)
    monitor.permitir(/^403 GET \/(recruiting|v2\/recruiting)\/blacklist$/)
    for (const ruta of [MENU.Blacklist, `${MENU.Blacklist}?busqueda=x`, '/v2/recruiting/blacklist']) {
      const r = await page.goto(ruta)
      expect(r?.status(), ruta).toBe(403)
      await expect(page.locator('.grilla-blacklist'), ruta).toHaveCount(0) // no abre la SPA
    }
    const listado = await page.request.get('/api/v1/recruiting/blacklist')
    expect(listado.status()).toBe(403)
  })

  test('sigue usando normalmente Candidatos, Búsquedas, Pipeline y Parámetros', async ({ page }) => {
    await lasDemasPantallasFuncionan(page)
  })
})

test.describe('administrador', () => {
  test.use({ storageState: estadoDe('admin') })

  test('mantiene su acceso: ve Blacklist una vez y la abre', async ({ page }) => {
    await abrirMenuRecruiting(page)
    await expect(enlace(page, MENU.Blacklist)).toHaveCount(1)
    await enlace(page, MENU.Blacklist).click()
    await esperarBlacklist(page)
  })
})

// --- Administración de permisos: casilla, guardado, persistencia y efecto en el menú y el acceso ----------------------

/** Abre el grupo desde Configuración → Permisos (botón «Editar» de su tarjeta) y muestra la pestaña Permisos. */
async function abrirGrupo(page: Page, nombre: string): Promise<void> {
  const r = await page.goto('/permisos/grupos')
  expect(r?.status()).toBe(200)
  const tarjeta = page.locator('div.group').filter({ has: page.getByRole('heading', { name: nombre, exact: true }) })
  await expect(tarjeta).toHaveCount(1)
  await tarjeta.locator('a[title="Editar"]').click()
  await expect(page).toHaveURL(/\/permisos\/grupos\/[0-9a-f-]{36}\/editar$/)
  await page.getByRole('button', { name: 'Permisos', exact: true }).click()
  await expect(page.locator(CASILLA_BLACKLIST)).toHaveCount(1)
}

/** Casillas marcadas del grupo abierto (para comprobar que guardar no toca las demás). */
const marcadas = (page: Page) =>
  page.locator('input[type="checkbox"][name^="permiso_"]').evaluateAll((cs) =>
    cs.filter((c) => (c as HTMLInputElement).checked).map((c) => (c as HTMLInputElement).name).sort(),
  )

async function guardarBlacklist(page: Page, nombre: string, habilitado: boolean): Promise<void> {
  await abrirGrupo(page, nombre)
  const antes = (await marcadas(page)).filter((n) => n !== 'permiso_recruiting.blacklist')
  // Los dos grupos tienen el módulo Recruiting: su acordeón ya viene abierto
  await page.locator(CASILLA_BLACKLIST).setChecked(habilitado)
  await page.getByRole('button', { name: 'Guardar Permisos' }).click()
  await expect(page.locator('#permisos-form-result')).toContainText('Permisos actualizados')

  await abrirGrupo(page, nombre) // persiste al volver a abrirlo
  if (habilitado) await expect(page.locator(CASILLA_BLACKLIST)).toBeChecked()
  else await expect(page.locator(CASILLA_BLACKLIST)).not.toBeChecked()
  expect((await marcadas(page)).filter((n) => n !== 'permiso_recruiting.blacklist')).toEqual(antes)
}

async function comprobarAcceso(browser: Browser, clave: 'blacklistCon' | 'blacklistSin', habilitado: boolean): Promise<void> {
  const contexto = await browser.newContext({ storageState: estadoDe(clave) })
  const page = await contexto.newPage()
  await abrirMenuRecruiting(page)
  await expect(page.locator('aside a', { hasText: 'Blacklist' })).toHaveCount(habilitado ? 1 : 0)
  for (const ruta of [MENU.Blacklist, '/v2/recruiting/blacklist']) {
    const r = await page.goto(ruta)
    expect(r?.status(), `${clave} ${ruta}`).toBe(habilitado ? 200 : 403)
  }
  expect((await page.request.get('/api/v1/recruiting/blacklist')).status()).toBe(habilitado ? 200 : 403)
  await contexto.close()
}

test.describe('administración de permisos (Configuración → Permisos)', () => {
  test.describe.configure({ mode: 'serial' })
  test.use({ storageState: estadoDe('admin') })

  test('la casilla Blacklist refleja cada grupo', async ({ page }) => {
    await abrirGrupo(page, GRUPO_CON_BLACKLIST)
    await expect(page.locator(CASILLA_BLACKLIST)).toBeChecked()
    await expect(page.locator('label', { has: page.locator(CASILLA_BLACKLIST) })).toContainText('Blacklist')
    await abrirGrupo(page, GRUPO_SIN_BLACKLIST)
    await expect(page.locator(CASILLA_BLACKLIST)).not.toBeChecked()
  })

  test('activar y desactivar Blacklist persiste y cambia el menú y el acceso del usuario', async ({ page, browser }) => {
    expect(semilla().usuarios.blacklistSin.email).toBe('e2e_blacklist_sin@dicsys.com')

    // SIN → se activa: ve Blacklist y entra; se vuelve a desactivar: deja de verla y de entrar
    await guardarBlacklist(page, GRUPO_SIN_BLACKLIST, true)
    await comprobarAcceso(browser, 'blacklistSin', true)
    await guardarBlacklist(page, GRUPO_SIN_BLACKLIST, false)
    await comprobarAcceso(browser, 'blacklistSin', false)

    // CON → se desactiva y se vuelve a activar (queda como la semilla)
    await guardarBlacklist(page, GRUPO_CON_BLACKLIST, false)
    await comprobarAcceso(browser, 'blacklistCon', false)
    await guardarBlacklist(page, GRUPO_CON_BLACKLIST, true)
    await comprobarAcceso(browser, 'blacklistCon', true)
  })
})
