import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { crearPdf, textoCv } from '../archivos'
import { estadoDe, expect, test } from '../fixtures'
import { FILAS, abrirGrilla, contarEnBase, filaDe, totalMostrado } from '../helpers'
import { sql } from '../stack'

/**
 * Blacklist de punta a punta (la ficha está en 04-ficha-candidato): pantalla Blacklist con datos reales (búsqueda,
 * filtro por motivo, paginación y reactivación), exclusión de la grilla general y de los candidatos sugeridos de una
 * búsqueda, rechazo de asignaciones y movimientos del pipeline, permisos (EXTERNOS, sin permiso) y aislamiento entre
 * empresas. Datos ficticios propios (sufijo único) en la base aislada E2E.
 */
const SUFIJO = Date.now().toString(36)
const DNI_VETADO = String(Date.now()).slice(-8)
// Skills propias: solo los candidatos de esta prueba coinciden con la búsqueda
const SKILL_A = `Kotlin${SUFIJO}`
const SKILL_B = `Scala${SUFIJO}`
// Ids de la migración 0007
const CONDUCTA = 1
const ABANDONO = 3
const CONFLICTO = 5

interface Creado {
  id: string
  nombre: string
  apellido: string
}

let api: ClienteApi
let busquedaId = ''
let normal: Creado
let vetado: Creado
let enProceso: Creado
const paginados: Creado[] = []

const crear = (nombre: string, apellido: string, extra: Record<string, unknown> = {}) =>
  api.post<Creado>('/recruiting/candidatos', {
    nombre,
    apellido,
    email: `${nombre}.${apellido}.${SUFIJO}@example.com`.toLowerCase(),
    seniority: 'Senior',
    habilidades: [],
    ...extra,
  })
const bloquear = (id: string, motivo: number) => api.post(`/recruiting/candidatos/${id}/blacklist`, { motivo_blacklist_id: motivo })
const reactivar = (id: string) => api.pedir('DELETE', `/recruiting/candidatos/${id}/blacklist`)
const enBlacklist = (id: string) => sql(`select is_blacklist from recruiting_candidatos where id='${id}'`)[0]?.[0] === 't'

test.beforeAll(async () => {
  api = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
  const b = await api.post<{ id: string }>('/recruiting/oportunidades', {
    cliente: 'Cliente E2E', titulo: `Blacklist E2E ${SUFIJO}`, estado: 'Abierta', seniority: 'Senior', modalidad: 'Remoto',
    vacantes: 1, skills: [SKILL_A, SKILL_B], habilidades: [], skills_deseadas: [],
  })
  busquedaId = b.id
  normal = await crear('Nora', `Normal${SUFIJO}`, { skills: [SKILL_A] })
  // Coincidencia total con la búsqueda: aun así no debe sugerirse mientras esté bloqueado
  vetado = await crear('Victor', `Vetado${SUFIJO}`, { skills: [SKILL_A, SKILL_B], dni: DNI_VETADO })
  enProceso = await crear('Elsa', `EnProceso${SUFIJO}`, { skills: [SKILL_A] })
  await bloquear(vetado.id, CONDUCTA)
  // Una gestión previa al bloqueo: tiene que quedar intacta
  await api.post(`/recruiting/oportunidades/${busquedaId}/candidatos`, { candidato_id: enProceso.id })
  await api.put(`/recruiting/oportunidades/${busquedaId}/candidatos/${enProceso.id}/etapa`, { etapa_actual: 'Screening' })
  await bloquear(enProceso.id, CONFLICTO)
  // 11 bloqueados más para la paginación (10 por página): 4 por Abandono y 7 por Conflicto de intereses
  for (let n = 0; n < 11; n++) {
    const c = await crear(`Pagina${n}`, `Paginada${SUFIJO}`)
    await bloquear(c.id, n < 4 ? ABANDONO : CONFLICTO)
    paginados.push(c)
  }
})

const FILAS_BLACKLIST = '.grilla-blacklist .p-datatable-tbody > tr:not(.p-datatable-empty-message)'

async function abrirBlacklist(page: Page): Promise<void> {
  await page.goto('/v2/recruiting/blacklist')
  await expect(page.getByRole('heading', { name: 'Blacklist', exact: true })).toBeVisible()
  await expect(page.locator('.grilla-blacklist .p-datatable-mask')).toHaveCount(0)
}

async function buscarEnBlacklist(page: Page, texto: string): Promise<void> {
  await page.getByLabel('Buscar en la Blacklist').fill(texto)
}

const sugeridos = (page: Page) => page.getByTestId('tabla-sugeridos')

/**
 * Pedido desde la página, como lo haría la pantalla: el navegador manda Origin y la cookie de sesión, así que pasa la
 * defensa CSRF de Flask y lo que responde es el backend (page.request no manda Origin y Flask lo corta con 403).
 */
async function desdeLaPagina(
  page: Page,
  metodo: string,
  ruta: string,
  cuerpo?: unknown,
): Promise<{ estado: number; datos: Record<string, unknown> }> {
  return page.evaluate(
    async ({ metodo, ruta, cuerpo }) => {
      const r = await fetch(ruta, {
        method: metodo,
        headers: { Accept: 'application/json', ...(cuerpo === undefined ? {} : { 'Content-Type': 'application/json' }) },
        body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
      })
      let datos: Record<string, unknown> = {}
      try {
        datos = (await r.json()) as Record<string, unknown>
      } catch {
        // sin cuerpo JSON
      }
      return { estado: r.status, datos }
    },
    { metodo, ruta, cuerpo },
  )
}

test.describe('pantalla Blacklist', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('muestra los bloqueados reales con su motivo y busca por nombre y por DNI', async ({ page }) => {
    await abrirBlacklist(page)
    // Todos los de esta prueba: figuran los 13 bloqueados y el normal no
    await buscarEnBlacklist(page, SUFIJO)
    await expect(page.getByText('Mostrando 1–10 de 13 personas')).toBeVisible()
    await buscarEnBlacklist(page, `Normal${SUFIJO}`)
    await expect(page.getByText('Ninguna persona coincide con los filtros')).toBeVisible()

    // El buscador de la pantalla compara el texto «nombre apellido DNI email» sin tildes ni mayúsculas
    await buscarEnBlacklist(page, `victor vetado${SUFIJO}`)
    await expect(page.locator(FILAS_BLACKLIST)).toHaveCount(1)
    const fila = page.locator(FILAS_BLACKLIST, { hasText: `Vetado${SUFIJO}, Victor` })
    await expect(fila).toContainText('Conducta inapropiada')
    await expect(fila).toContainText(`DNI ${DNI_VETADO}`)
    await buscarEnBlacklist(page, DNI_VETADO)
    await expect(page.locator(FILAS_BLACKLIST)).toHaveCount(1)
    await expect(page.locator(FILAS_BLACKLIST)).toContainText(`Vetado${SUFIJO}`)
    await buscarEnBlacklist(page, `no-existe-${SUFIJO}`)
    await expect(page.getByText('Ninguna persona coincide con los filtros')).toBeVisible()
  })

  test('filtra por motivo y pagina de a 10', async ({ page }) => {
    await abrirBlacklist(page)
    await buscarEnBlacklist(page, `Paginada${SUFIJO}`)
    await expect(page.getByText('Mostrando 1–10 de 11 personas')).toBeVisible()
    await expect(page.locator(FILAS_BLACKLIST)).toHaveCount(10)
    await page.locator('.p-paginator-next').click()
    await expect(page.getByText('Mostrando 11–11 de 11 personas')).toBeVisible()
    await expect(page.locator(FILAS_BLACKLIST)).toHaveCount(1)

    await page.getByLabel('Filtrar por motivo').click()
    await page.getByRole('option', { name: 'Abandono del proceso', exact: true }).click()
    await expect(page.getByText('Mostrando 1–4 de 4 personas')).toBeVisible()
    await expect(page.locator(FILAS_BLACKLIST)).toHaveCount(4)
    for (const fila of await page.locator(FILAS_BLACKLIST).all()) await expect(fila).toContainText('Abandono del proceso')
  })

  test('reactivar desde la pantalla lo quita del listado y de la Blacklist', async ({ page, monitor }) => {
    const c = paginados[10]!
    await abrirBlacklist(page)
    await buscarEnBlacklist(page, `Paginada${SUFIJO}`)
    const fila = page.locator(FILAS_BLACKLIST, { hasText: `${c.apellido}, ${c.nombre}` })
    await page.getByLabel('Filtrar por motivo').click()
    await page.getByRole('option', { name: 'Conflicto de intereses', exact: true }).click()
    await fila.click()
    await page.getByRole('button', { name: 'Reactivar persona' }).click()
    // Cancelar la confirmación no hace nada
    await page.getByRole('button', { name: 'Cancelar' }).click()
    expect(monitor.mutacionesDe(/blacklist/)).toHaveLength(0)
    await page.getByRole('button', { name: 'Reactivar persona' }).click()
    await page.getByRole('button', { name: 'Sí, reactivar' }).click()
    await expect(page.getByText('Persona reactivada correctamente. Se quitó de Blacklist')).toBeVisible()
    await expect(fila).toHaveCount(0)
    expect(monitor.mutacionesDe(/blacklist/).map((m) => `${m.metodo} ${m.url}`)).toEqual([
      `DELETE /api/v1/recruiting/candidatos/${c.id}/blacklist`,
    ])
    expect(enBlacklist(c.id)).toBe(false)
    // Al recargar sigue fuera
    await abrirBlacklist(page)
    await buscarEnBlacklist(page, `Paginada${SUFIJO}`)
    await expect(page.getByText('Mostrando 1–10 de 10 personas')).toBeVisible()
  })
})

test.describe('grilla general', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('no muestra a los bloqueados, sí a los normales, y el total coincide con la base sin bloqueados', async ({ page }) => {
    await abrirGrilla(page, `?busqueda=${SUFIJO}`)
    await expect(filaDe(page, `Normal${SUFIJO}`)).toHaveCount(1)
    await expect(filaDe(page, `Vetado${SUFIJO}`)).toHaveCount(0)
    await expect(filaDe(page, `EnProceso${SUFIJO}`)).toHaveCount(0)
    // Normal + el paginado ya reactivado
    expect(await totalMostrado(page)).toBe(2)

    // Filtro + paginación: el total general es el de la base sin los bloqueados
    await abrirGrilla(page, '?seniority=Senior')
    expect(await totalMostrado(page)).toBe(contarEnBase("seniority='Senior'"))
    expect(contarEnBase("seniority='Senior'")).toBeLessThan(
      Number(sql("select count(*) from recruiting_candidatos where activo and deleted_at is null and seniority='Senior'")[0]?.[0]),
    )
  })

  test('al reactivar vuelve a aparecer en la grilla', async ({ page }) => {
    const c = paginados[0]!
    await abrirGrilla(page, `?busqueda=${c.apellido}`)
    await expect(filaDe(page, `${c.nombre}`)).toHaveCount(0)
    await reactivar(c.id)
    await abrirGrilla(page, `?busqueda=${c.apellido}`)
    await expect(filaDe(page, `${c.nombre}`)).toHaveCount(1)
  })
})

test.describe('bloquear desde la ficha vuelve a la grilla', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('desde una grilla filtrada y en la página 2: vuelve a esa grilla, avisa y el bloqueado ya no aparece', async ({ page, monitor }) => {
    // 22 candidatos con el mismo apellido: con 20 por página, la página 2 tiene los 2 más antiguos (Item00 e Item01)
    const apellido = `Lote${SUFIJO}`
    const lote: Creado[] = []
    for (let n = 0; n < 22; n++) lote.push(await crear(`Item${String(n).padStart(2, '0')}`, apellido))
    const elegido = lote[0]!
    await abrirGrilla(page, `?busqueda=${apellido}&limit=20&page=2`)
    expect(await totalMostrado(page)).toBe(22)
    await expect(page.locator(FILAS)).toHaveCount(2)

    // Entra a la ficha desde la grilla (enlace del nombre), elige el motivo y confirma
    await filaDe(page, elegido.nombre).getByRole('link', { name: `${elegido.nombre} ${apellido}` }).click()
    await expect(page.getByTestId('detalle-nombre')).toHaveText(`${elegido.nombre} ${apellido}`)
    await page.locator('#btn-agregar-blacklist').click()
    const modal = page.getByRole('dialog', { name: 'Agregar candidato a Blacklist' })
    await modal.getByTestId('motivo-blacklist').selectOption({ label: 'Otro motivo' })
    await modal.getByTestId('confirmar-blacklist').click()

    // Vuelve sola a la misma grilla: filtro y página conservados, aviso de éxito y sin el bloqueado
    await expect(page).toHaveURL(/\/v2\/recruiting\/candidatos\?/)
    const url = new URL(page.url())
    expect([url.searchParams.get('busqueda'), url.searchParams.get('page'), url.searchParams.get('limit')]).toEqual([apellido, '2', '20'])
    expect(url.searchParams.has('aviso')).toBe(false)
    await expect(page.getByText('El candidato se agregó a la Blacklist.')).toBeVisible()
    await expect(page.locator('.p-datatable-mask')).toHaveCount(0)
    expect(await totalMostrado(page)).toBe(21)
    await expect(page.locator(FILAS)).toHaveCount(1)
    await expect(filaDe(page, elegido.nombre)).toHaveCount(0)
    expect(enBlacklist(elegido.id)).toBe(true)
    expect(monitor.mutacionesDe(/blacklist/).map((m) => m.metodo)).toEqual(['POST'])
  })

  test('si el bloqueo falla no navega: el error queda en el modal y la ficha sigue abierta', async ({ page, monitor }) => {
    monitor.permitir(/^409 POST \/api\/v1\/recruiting\/candidatos\/[^/]+\/blacklist$/)
    const c = await crear('Falla', `SinNavegar${SUFIJO}`)
    await page.goto(`/recruiting/candidatos/${c.id}`)
    await page.locator('#btn-agregar-blacklist').click()
    const modal = page.getByRole('dialog', { name: 'Agregar candidato a Blacklist' })
    await modal.getByTestId('motivo-blacklist').selectOption({ label: 'Otro motivo' })
    await bloquear(c.id, CONDUCTA) // otro usuario lo bloqueó mientras tanto
    await modal.getByTestId('confirmar-blacklist').click()

    await expect(modal.getByRole('alert')).toHaveText('El candidato ya está en la Blacklist.')
    await expect(page).toHaveURL(new RegExp(`/v2/recruiting/candidatos/${c.id}$`))
    await expect(page.getByText('El candidato se agregó a la Blacklist.')).toHaveCount(0)
  })
})

test.describe('candidatos sugeridos de una búsqueda (Smart Matching)', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('el bloqueado no se sugiere aunque tenga mayor coincidencia; al reactivarlo vuelve', async ({ page }) => {
    const auxiliar = await crear('Vera', `Vetada2${SUFIJO}`, { skills: [SKILL_A, SKILL_B] })
    await bloquear(auxiliar.id, CONDUCTA)
    await page.goto(`/recruiting/oportunidades/${busquedaId}`)
    await expect(sugeridos(page)).toBeVisible()
    await expect(sugeridos(page).locator('tr', { hasText: `Normal${SUFIJO}` })).toHaveCount(1)
    await expect(sugeridos(page).locator('tr', { hasText: `Vetada2${SUFIJO}` })).toHaveCount(0)
    await expect(sugeridos(page).locator('tr', { hasText: `Vetado${SUFIJO}` })).toHaveCount(0)

    await reactivar(auxiliar.id)
    await page.reload()
    const fila = sugeridos(page).locator('tr', { hasText: `Vetada2${SUFIJO}` })
    await expect(fila).toHaveCount(1)
    await expect(fila.getByTestId('porcentaje-match')).toContainText('100%')
  })
})

test.describe('asignaciones y pipeline', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('asignar o mover a un bloqueado se rechaza (409) y la gestión previa queda intacta; un normal sí opera', async ({ page, monitor }) => {
    monitor.permitir(/^409 (POST|PUT) \/recruiting\/oportunidades\//)
    await page.goto('/v2/recruiting/blacklist')

    // Asignar por id, por la ruta de Flask que usan las pantallas
    const asignar = await desdeLaPagina(page, 'POST', `/recruiting/oportunidades/${busquedaId}/candidatos`, {
      candidato_id: vetado.id,
    })
    expect(asignar.estado).toBe(409)
    expect(asignar.datos.error).toBe('No se puede asignar este candidato porque está en Blacklist')
    expect(sql(`select count(*) from recruiting_postulaciones where candidato_id='${vetado.id}'`)[0]?.[0]).toBe('0')
    expect(sql(`select count(*) from "recruiting_gestionBusqueda" where candidato_id='${vetado.id}'`)[0]?.[0]).toBe('0')

    // Mover al que ya estaba en el pipeline antes de bloquearlo
    const historialAntes = sql(`select count(*) from recruiting_historial_pipeline where candidato_id='${enProceso.id}'`)[0]?.[0]
    for (const datos of [{ etapa_actual: 'Entrevista RRHH' }, { etapa_actual: 'Descartados', estado: 'Descartado', motivo_descarte: 'X' }]) {
      const mover = await desdeLaPagina(page, 'PUT', `/recruiting/oportunidades/${busquedaId}/candidatos/${enProceso.id}/etapa`, datos)
      expect(mover.estado).toBe(409)
      expect(mover.datos.error).toBe('No se puede mover este candidato en el pipeline porque está en Blacklist')
    }
    expect(sql(`select etapa_actual, estado, activo, deleted_at is null from "recruiting_gestionBusqueda" where candidato_id='${enProceso.id}'`)).toEqual([
      ['Screening', 'En proceso', 't', 't'],
    ])
    expect(sql(`select count(*) from recruiting_postulaciones where candidato_id='${enProceso.id}' and deleted_at is null`)[0]?.[0]).toBe('1')
    expect(sql(`select count(*) from recruiting_historial_pipeline where candidato_id='${enProceso.id}'`)[0]?.[0]).toBe(historialAntes)

    // El candidato normal se asigna y se mueve
    const ok = await desdeLaPagina(page, 'POST', `/recruiting/oportunidades/${busquedaId}/candidatos`, { candidato_id: normal.id })
    expect(ok.estado).toBe(201)
    const movido = await desdeLaPagina(page, 'PUT', `/recruiting/oportunidades/${busquedaId}/candidatos/${normal.id}/etapa`, {
      etapa_actual: 'Screening',
    })
    expect(movido.estado).toBe(200)

    // Kanban: el bloqueado no aparece en el Pipeline de la búsqueda (el normal sí); su gestión se conserva y se sigue
    // viendo en «Candidatos asignados» de la búsqueda
    await page.goto(`/recruiting/oportunidades/${busquedaId}/pipeline`)
    await expect(page.getByText(`Normal${SUFIJO}`).first()).toBeVisible()
    await expect(page.getByText(`EnProceso${SUFIJO}`)).toHaveCount(0)
    await page.goto(`/recruiting/oportunidades/${busquedaId}`)
    await expect(page.getByTestId('tabla-asignados').locator('tr', { hasText: `EnProceso${SUFIJO}` })).toHaveCount(1)

    // Al reactivarlo vuelve al Pipeline con la etapa que tenía
    await reactivar(enProceso.id)
    await page.goto(`/recruiting/oportunidades/${busquedaId}/pipeline`)
    await expect(page.getByText(`EnProceso${SUFIJO}`).first()).toBeVisible()
    await bloquear(enProceso.id, CONFLICTO)
  })
})

test.describe('carga de CV de un bloqueado', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('la carga individual desde la grilla se rechaza con el aviso de Blacklist y no toca la ficha', async ({ page, monitor }) => {
    monitor.permitir(/^409 POST \/recruiting\/candidatos\/cargar-cv$/)
    const email = `victor.vetado${SUFIJO}@example.com`
    sql(`update recruiting_candidatos set email='${email}' where id='${vetado.id}'`) // email fijo para el CV
    await abrirGrilla(page)
    await page.getByTestId('abrir-carga-individual').click()
    await page.getByTestId('cv-individual-input').setInputFiles({
      name: 'cv-vetado.pdf',
      mimeType: 'application/pdf',
      buffer: crearPdf(textoCv({ nombre: 'Otro', apellido: 'Nombre', email })),
    })
    await page.getByTestId('procesar-cv-individual').click()

    await expect(page.getByTestId('error-carga-cv')).toHaveText(
      `El candidato con el email ${email} está en Blacklist: no se cargó el CV ni se modificó su ficha.`,
    )
    expect(sql(`select count(*) from recruiting_candidatos where lower(email)='${email}'`)[0]?.[0]).toBe('1')
    expect(sql(`select nombre, is_blacklist from recruiting_candidatos where id='${vetado.id}'`)).toEqual([['Victor', 't']])
  })
})

test.describe('permisos', () => {
  test('EXTERNOS: no ve ni opera sobre candidatos ajenos; la Blacklist solo muestra los suyos', async ({ browser }) => {
    const contexto = await browser.newContext({ storageState: estadoDe('externo') })
    const page = await contexto.newPage()
    await abrirBlacklist(page)
    await expect(page.locator(FILAS_BLACKLIST, { hasText: `Vetado${SUFIJO}` })).toHaveCount(0)
    const quitar = await desdeLaPagina(page, 'DELETE', `/api/v1/recruiting/candidatos/${vetado.id}/blacklist`)
    expect(quitar.estado).toBe(403)
    expect(quitar.datos.detail).toBe('No tenes permiso para acceder a este candidato.')
    expect(enBlacklist(vetado.id)).toBe(true)
    // Su propio candidato sí lo puede bloquear y verlo en la Blacklist
    const propio = await desdeLaPagina(page, 'POST', '/api/v1/recruiting/candidatos', {
      nombre: 'Propio',
      apellido: `DelExterno${SUFIJO}`,
      email: `propio.${SUFIJO}@example.com`,
      habilidades: [],
    })
    expect(propio.estado).toBe(201)
    const bloqueo = await desdeLaPagina(page, 'POST', `/api/v1/recruiting/candidatos/${String(propio.datos.id)}/blacklist`, {
      motivo_blacklist_id: CONDUCTA,
    })
    expect(bloqueo.estado).toBe(200)
    await abrirBlacklist(page)
    await expect(page.locator(FILAS_BLACKLIST)).toHaveCount(1)
    await expect(page.locator(FILAS_BLACKLIST)).toContainText(`DelExterno${SUFIJO}`)
    await contexto.close()
  })

  test('sin los ítems Candidatos y Blacklist: ni el menú ni el acceso directo, y la API responde 403', async ({ browser }) => {
    const contexto = await browser.newContext({ storageState: estadoDe('sinPermiso') })
    const page = await contexto.newPage()
    await page.goto('/recruiting/dashboard')
    await expect(page.locator('aside a', { hasText: 'Blacklist' })).toHaveCount(0)
    expect((await page.goto('/v2/recruiting/blacklist'))?.status()).toBe(403)
    expect((await page.goto('/recruiting/blacklist'))?.status()).toBe(403)
    const listado = await page.request.get('/api/v1/recruiting/blacklist')
    expect(listado.status()).toBe(403)
    const bloqueo = await desdeLaPagina(page, 'POST', `/api/v1/recruiting/candidatos/${normal.id}/blacklist`, {
      motivo_blacklist_id: CONDUCTA,
    })
    expect(bloqueo.estado).toBe(403)
    expect(String(bloqueo.datos.detail)).not.toContain('Origen')
    expect(enBlacklist(normal.id)).toBe(false)
    await contexto.close()
  })
})

test.describe('aislamiento entre empresas', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('los candidatos de otra empresa, bloqueados o no, no aparecen ni se pueden operar', async ({ page, monitor }) => {
    monitor.permitir(/^404 (POST|DELETE) \/api\/v1\/recruiting\/candidatos\/[^/]+\/blacklist$/)
    // Otra empresa y dos candidatos suyos, escritos directo en la base aislada (copia de la empresa del E2E)
    const [otra] = sql(
      `insert into core_empresas select (jsonb_populate_record(null::core_empresas, to_jsonb(e) || jsonb_build_object(` +
        `'id', gen_random_uuid(), 'cuit', '30-${DNI_VETADO}-9', 'razon_social', 'Otra Empresa E2E ${SUFIJO}'))).* ` +
        `from core_empresas e limit 1 returning id`,
    )
    const empresaOtra = otra![0]!
    const insertar = (apellido: string, bloqueado: boolean) =>
      sql(
        `insert into recruiting_candidatos (id, empresa_id, nombre, apellido, email, estado, activo, is_blacklist, ` +
          `motivo_blacklist_id, blacklist_date, created_at, updated_at) values (gen_random_uuid(), '${empresaOtra}', ` +
          `'Ajeno', '${apellido}', '${apellido.toLowerCase()}@example.com', 'Activo', true, ${bloqueado}, ` +
          `${bloqueado ? CONDUCTA : 'null'}, ${bloqueado ? 'now()' : 'null'}, now(), now()) returning id`,
      )[0]![0]!
    const ajenoBloqueado = insertar(`AjenoVetado${SUFIJO}`, true)
    insertar(`AjenoNormal${SUFIJO}`, false)

    await abrirBlacklist(page)
    await buscarEnBlacklist(page, `Ajeno`)
    await expect(page.getByText('Ninguna persona coincide con los filtros')).toBeVisible()
    await abrirGrilla(page, `?busqueda=Ajeno${SUFIJO}`)
    expect(await totalMostrado(page)).toBe(0)
    const quitar = await desdeLaPagina(page, 'DELETE', `/api/v1/recruiting/candidatos/${ajenoBloqueado}/blacklist`)
    expect(quitar.estado).toBe(404)
    const bloqueo = await desdeLaPagina(page, 'POST', `/api/v1/recruiting/candidatos/${ajenoBloqueado}/blacklist`, {
      motivo_blacklist_id: CONDUCTA,
    })
    expect(bloqueo.estado).toBe(404)
    expect(enBlacklist(ajenoBloqueado)).toBe(true)
  })
})
