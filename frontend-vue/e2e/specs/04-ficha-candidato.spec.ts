import { estadoDe, expect, semilla, test } from '../fixtures'
import { esperarGrilla, filaDe } from '../helpers'

/**
 * Ver candidato (ficha). Criterio legacy (candidato_detalle.html): modo lectura con todos los campos en solo lectura,
 * valores por defecto cuando faltan datos (Seniority «Semi Senior», Modalidad «Remoto», Fuente «Portal Propio»,
 * Disponibilidad «Inmediata»), pretensión «$ 1.500.000 ARS» / «US$ … USD» / «-», botones Agregar / Quitar de Blacklist (con
 * motivo del catálogo y confirmación), Editar (abre la edición Vue) y Volver (?volver=).
 */
test.use({ storageState: estadoDe('autorizado') })

const ir = async (page: import('@playwright/test').Page, id: string, query = '') => {
  await page.goto(`/recruiting/candidatos/${id}${query}`)
  await expect(page.getByTestId('detalle-nombre')).toBeVisible()
}
const valor = (page: import('@playwright/test').Page, etiqueta: string) => page.locator('label', { hasText: etiqueta }).first().locator('xpath=following-sibling::*[1]')

test.describe('acceso desde la grilla', () => {
  test('el nombre y el ojo de cada fila llevan a la ficha (/recruiting/candidatos/<id>)', async ({ page }) => {
    const c = semilla().candidatos.completo!
    await page.goto(`/recruiting/candidatos?busqueda=${c.email}`)
    await esperarGrilla(page)
    const fila = filaDe(page, c.apellido)
    await expect(fila.getByTestId('accion-ver')).toHaveAttribute('href', `/recruiting/candidatos/${c.id}`)
    await expect(fila.getByRole('link', { name: 'Camila Completa' })).toHaveAttribute('href', `/recruiting/candidatos/${c.id}`)
    await fila.getByTestId('accion-ver').click()
    await expect(page).toHaveURL(new RegExp(`/v2/recruiting/candidatos/${c.id}$`))
    await expect(page.getByTestId('detalle-nombre')).toHaveText('Camila Completa')
  })
})

test.describe('datos mostrados', () => {
  test('candidato completo: todas las secciones y valores', async ({ page }) => {
    const c = semilla().candidatos.completo!
    await ir(page, c.id)
    await expect(page.getByTestId('detalle-nombre')).toHaveText('Camila Completa')
    await expect(page.locator('h1 + span')).toHaveText('Activo')
    await expect(page.locator('h1').locator('xpath=ancestor::div[2]//p')).toHaveText('Desarrollador Backend')
    // Datos personales y de contacto
    await expect(page.getByRole('heading', { name: 'Datos Personales y Contacto' })).toBeVisible()
    await expect(page.locator('input[placeholder="Nombres"]')).toHaveValue('Camila')
    await expect(page.locator('input[placeholder="Apellido"]')).toHaveValue('Completa')
    await expect(page.locator('input[placeholder="ejemplo@correo.com"]')).toHaveValue('camila.completa@example.com')
    await expect(page.locator('input[placeholder="ej: +54 9 351 1234567"]')).toHaveValue('+5493515550101')
    await expect(page.getByTestId('detalle-provincia')).toContainText('Cordoba')
    await expect(page.getByTestId('detalle-ciudad')).toContainText('Cordoba Capital')
    await expect(page.locator('input[placeholder="https://linkedin.com/in/usuario"]')).toHaveValue('https://linkedin.com/in/camila-completa')
    await expect(page.getByTitle('Abrir perfil de LinkedIn')).toHaveAttribute('href', 'https://linkedin.com/in/camila-completa')
    await expect(page.locator('input[placeholder="—"]')).toHaveValue('30111222')
    await expect(page.locator('input[placeholder="DD-MM-YYYY"]')).toHaveValue('17-05-1990')
    // Perfil profesional
    await expect(page.getByRole('heading', { name: 'Perfil Profesional' })).toBeVisible()
    await expect(page.getByTestId('detalle-puesto')).toContainText('Desarrollador Backend')
    await expect(page.getByTestId('detalle-seniority')).toHaveValue('Semi Senior')
    await expect(page.getByTestId('detalle-modalidad')).toHaveValue('Híbrido')
    await expect(page.getByTestId('detalle-salario')).toHaveText('$ 1.500.000 ARS')
    await expect(page.locator('input[placeholder="Portal Propio"]')).toHaveValue('LinkedIn')
    await expect(page.getByTestId('detalle-skills').locator('span.inline-flex')).toHaveCount(5)
    await expect(page.getByTestId('detalle-habilidades')).toContainText('Liderazgo')
    await expect(page.getByTestId('detalle-habilidades')).toContainText('Trabajo en equipo')
    await expect(page.getByTestId('detalle-disponibilidad')).toHaveValue('Inmediata')
    await expect(page.locator('textarea')).toHaveValue('')
    // Todos los campos son de solo lectura
    for (const e of await page.locator('form input, form select, form textarea').all()) await expect(e).toBeDisabled()
    // Sin errores de carga ni aviso de ubicación registrada distinta
    await expect(page.getByText('Ubicación registrada:')).toHaveCount(0)
    await expect(page.getByTestId('perfiles-puesto-error')).toHaveCount(0)
  })

  test('pretensión en dólares', async ({ page }) => {
    await ir(page, semilla().candidatos.usd!.id)
    await expect(page.getByTestId('detalle-salario')).toHaveText('US$ 4.200 USD')
    await expect(page.getByTestId('detalle-provincia')).toContainText('Buenos Aires')
    await expect(page.getByTestId('detalle-modalidad')).toHaveValue('Remoto')
  })

  test('candidato casi vacío: valores por defecto y textos de «sin datos»', async ({ page }) => {
    await ir(page, semilla().candidatos.vacio!.id)
    await expect(page.getByTestId('detalle-nombre')).toHaveText('Vera Vacia')
    await expect(page.locator('h1').locator('xpath=ancestor::div[2]//p')).toHaveText('Ficha del Candidato')
    await expect(page.getByTestId('detalle-seniority')).toHaveValue('Semi Senior')
    await expect(page.getByTestId('detalle-modalidad')).toHaveValue('Remoto')
    await expect(page.locator('input[placeholder="Portal Propio"]')).toHaveValue('Portal Propio')
    await expect(page.getByTestId('detalle-salario')).toHaveText('-')
    await expect(page.getByTestId('detalle-skills')).toHaveText('Sin tecnologías registradas.')
    await expect(page.getByTestId('detalle-habilidades')).toHaveText('Sin habilidades o competencias registradas.')
    await expect(page.getByTestId('detalle-provincia')).toContainText('Seleccionar provincia...')
    await expect(page.getByTestId('detalle-ciudad')).toContainText('Seleccionar ciudad...')
    await expect(page.getByTestId('detalle-puesto')).toContainText('Seleccionar puesto...')
    await expect(page.locator('input[placeholder="DD-MM-YYYY"]')).toHaveValue('')
    await expect(page.getByText('Sin archivo cargado')).toBeVisible()
    await expect(page.getByText('No disponible')).toHaveCount(0)
    await expect(page.getByTestId('descargar-cv')).toHaveCount(0)
    await expect(page.getByText('Vera_Vacia_CV')).toHaveCount(0)
    await expect(page.getByText('Documento digital adjunto')).toHaveCount(0)
  })

  test('estados del encabezado: color según el estado', async ({ page }) => {
    await ir(page, semilla().candidatos.rechazado!.id)
    await expect(page.locator('h1 + span')).toHaveText('Rechazado')
    await expect(page.locator('h1 + span')).toHaveClass(/bg-red-100/)
    await ir(page, semilla().candidatos.sinrespuesta!.id)
    await expect(page.locator('h1 + span')).toHaveText('Sin respuesta')
    await expect(page.locator('h1 + span')).toHaveClass(/bg-amber-100/)
  })

  test('CV adjunto: nombre del archivo y descarga real del documento', async ({ page }) => {
    await ir(page, semilla().candidatos.cv!.id)
    await expect(page.getByText('Documento digital adjunto')).toBeVisible()
    const enlace = page.getByTestId('descargar-cv')
    await expect(enlace).toHaveAttribute('target', '_blank')
    const href = (await enlace.getAttribute('href'))!
    expect(href.startsWith('/storage/')).toBe(true)
    const r = await page.request.get(href)
    expect(r.status()).toBe(200)
    expect(r.headers()['content-type']).toContain('pdf')
    expect((await r.body()).subarray(0, 4).toString()).toBe('%PDF')
  })
})

test.describe('acciones del encabezado', () => {
  // Motivos reales: los seis que carga la migración 0007 en recruiting_motivos_blacklist.
  const MOTIVOS = ['Conducta inapropiada', 'Datos falsos en el CV', 'Abandono del proceso', 'Incumplimiento de acuerdos', 'Conflicto de intereses', 'Otro motivo']

  test('Agregar a Blacklist: modal con los motivos del catálogo, motivo obligatorio, Cancelar y clic afuera cierran sin llamar al backend', async ({ page, monitor }) => {
    await ir(page, semilla().candidatos.completo!.id)
    await page.locator('#btn-agregar-blacklist').click()
    const modal = page.getByRole('dialog', { name: 'Agregar candidato a Blacklist' })
    await expect(modal).toContainText('¿Está seguro de que desea incorporar este candidato a la Blacklist?')
    await expect(modal).toContainText('Camila Completa')
    await expect(modal.getByText('Seleccione un motivo *')).toBeVisible()
    const combo = modal.getByTestId('motivo-blacklist')
    await expect(combo.locator('option:not([disabled])')).toHaveText(MOTIVOS)
    // Sin motivo no se puede confirmar
    await expect(modal.getByTestId('confirmar-blacklist')).toBeDisabled()
    await combo.selectOption({ label: 'Abandono del proceso' })
    await expect(modal.getByTestId('confirmar-blacklist')).toBeEnabled()
    await modal.getByRole('button', { name: 'Cancelar' }).click()
    await expect(modal).toHaveCount(0)
    // Al volver a abrir, el motivo arranca vacío
    await page.locator('#btn-agregar-blacklist').click()
    await expect(modal.getByTestId('confirmar-blacklist')).toBeDisabled()
    await page.mouse.click(5, 5) // clic fuera de la tarjeta: cierra (legacy: @click.self)
    await expect(modal).toHaveCount(0)
    expect(monitor.mutaciones, 'no llama a ningún endpoint').toHaveLength(0)
  })

  // Legacy: <div @keydown.escape.window="confirmarBlacklist = false"> (Alpine). En Vue `.window` no existe como modificador.
  test('Agregar a Blacklist: la tecla Escape cierra el modal', async ({ page }) => {
    await ir(page, semilla().candidatos.completo!.id)
    await page.locator('#btn-agregar-blacklist').click()
    const modal = page.getByRole('dialog', { name: 'Agregar candidato a Blacklist' })
    await expect(modal).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(modal).toHaveCount(0, { timeout: 3000 })
  })

  test('Blacklist: bloquear desde la ficha, verlo en la pantalla Blacklist y reactivar desde la ficha y desde la pantalla', async ({ page, monitor }) => {
    const c = semilla().candidatos.usd!
    await ir(page, c.id)
    await expect(page.getByTestId('indicador-blacklist')).toHaveCount(0)

    // Bloqueo con motivo: ficha abierta directamente, así que vuelve a la grilla general con el aviso de éxito
    await page.locator('#btn-agregar-blacklist').click()
    const modal = page.getByRole('dialog', { name: 'Agregar candidato a Blacklist' })
    await modal.getByTestId('motivo-blacklist').selectOption({ label: 'Datos falsos en el CV' })
    await modal.getByTestId('confirmar-blacklist').click()
    await expect(page).toHaveURL(/\/v2\/recruiting\/candidatos(\?(?!.*aviso=).*)?$/)
    await expect(page.getByText('El candidato se agregó a la Blacklist.')).toBeVisible()
    expect(monitor.mutacionesDe(/blacklist/).map((m) => [m.metodo, m.cuerpo])).toEqual([['POST', '{"motivo_blacklist_id":2}']])

    // En la ficha (y al recargarla) figura bloqueado, con motivo y fecha, y la acción pasa a ser «Quitar»
    await ir(page, c.id)
    await expect(page.getByTestId('indicador-blacklist')).toHaveText('En Blacklist')
    await expect(page.getByTestId('detalle-blacklist')).toContainText('Motivo: Datos falsos en el CV')
    await expect(page.getByTestId('detalle-blacklist')).toContainText(/Desde el \d{2}\/\d{2}\/\d{4} \d{2}:\d{2}/)
    await expect(page.locator('#btn-agregar-blacklist')).toHaveCount(0)
    await expect(page.locator('#btn-quitar-blacklist')).toBeVisible()
    await page.reload()
    await expect(page.getByTestId('indicador-blacklist')).toBeVisible()

    // Aparece en la pantalla Blacklist con su motivo
    await page.goto('/v2/recruiting/blacklist')
    const fila = page.locator('tr', { hasText: `${c.apellido}, ${c.nombre}` })
    await expect(fila).toContainText('Datos falsos en el CV')

    // Reactivación desde la ficha: Cancelar no hace nada; Confirmar lo quita
    await ir(page, c.id)
    await page.locator('#btn-quitar-blacklist').click()
    const quitar = page.getByRole('dialog', { name: 'Quitar candidato de Blacklist' })
    await expect(quitar).toContainText('¿Está seguro de que desea quitar este candidato de la Blacklist?')
    await quitar.getByRole('button', { name: 'Cancelar' }).click()
    await expect(quitar).toHaveCount(0)
    await expect(page.getByTestId('indicador-blacklist')).toBeVisible()
    await page.locator('#btn-quitar-blacklist').click()
    await quitar.getByTestId('confirmar-quitar-blacklist').click()
    await expect(page.getByRole('status')).toHaveText('El candidato se quitó de la Blacklist.')
    await expect(page.getByTestId('indicador-blacklist')).toHaveCount(0)
    await expect(page.locator('#btn-agregar-blacklist')).toBeVisible()

    // Reactivación desde la pantalla Blacklist
    await page.locator('#btn-agregar-blacklist').click()
    await modal.getByTestId('motivo-blacklist').selectOption({ label: 'Otro motivo' })
    await modal.getByTestId('confirmar-blacklist').click()
    await expect(page.getByText('El candidato se agregó a la Blacklist.')).toBeVisible()
    await page.goto('/v2/recruiting/blacklist')
    await fila.click()
    await page.getByRole('button', { name: 'Reactivar persona' }).click()
    await page.getByRole('button', { name: 'Sí, reactivar' }).click()
    await expect(page.getByText('Persona reactivada correctamente. Se quitó de Blacklist')).toBeVisible()
    await expect(fila).toHaveCount(0)
    await ir(page, c.id)
    await expect(page.getByTestId('indicador-blacklist')).toHaveCount(0)
    expect(monitor.mutacionesDe(/blacklist/).map((m) => m.metodo)).toEqual(['POST', 'DELETE', 'POST', 'DELETE'])
  })

  test('Editar abre la pantalla de edición (Vue) con el formulario cargado', async ({ page }) => {
    const c = semilla().candidatos.completo!
    await ir(page, c.id, '?volver=/recruiting/candidatos?page=2')
    await page.getByTestId('editar').click()
    await expect(page).toHaveURL(new RegExp(`/v2/recruiting/candidatos/${c.id}/editar`))
    await expect(page.getByRole('heading', { name: 'Editar Ficha del Candidato' })).toBeVisible()
    await expect(page.getByText('Modo Edición')).toBeVisible()
    await expect(page.locator('input[name="nombre"]')).toHaveValue('Camila')
    await expect(page.locator('input[name="nombre"]')).toBeEnabled()
    await expect(page.getByTestId('guardar-superior')).toBeVisible()
    // Cancelar vuelve a la ficha conservando ?volver=
    await page.getByTestId('cancelar').click()
    await expect(page).toHaveURL(new RegExp(`/v2/recruiting/candidatos/${c.id}\\?volver=`))
    await expect(page.getByTestId('detalle-nombre')).toHaveText('Camila Completa')
  })

  test('Volver: respeta ?volver= de Recruiting, ignora destinos externos y por defecto va al listado', async ({ page }) => {
    const id = semilla().candidatos.completo!.id
    await ir(page, id, '?volver=/recruiting/candidatos?page=2%26limit=50')
    await expect(page.getByTestId('volver')).toHaveAttribute('href', '/recruiting/candidatos?page=2&limit=50')
    await page.getByTestId('volver').click()
    await expect(page).toHaveURL(/\/v2\/recruiting\/candidatos\?page=2&limit=50/)

    await ir(page, id, '?volver=https://sitio-externo.example/x')
    await expect(page.getByTestId('volver')).toHaveAttribute('href', '/recruiting/candidatos')
    await ir(page, id, '?volver=/otra/ruta')
    await expect(page.getByTestId('volver')).toHaveAttribute('href', '/recruiting/candidatos')
    await ir(page, id)
    await page.getByTestId('volver').click()
    await expect(page).toHaveURL(/\/v2\/recruiting\/candidatos$/)
  })
})

test.describe('casos de error', () => {
  test('un candidato inexistente muestra el mensaje del backend con «Volver» (el legacy redirigía al listado con ese aviso)', async ({ page, monitor }) => {
    monitor.permitir(/^404 GET \/api\/v1\/recruiting\/candidatos\//)
    await page.goto('/recruiting/candidatos/00000000-0000-4000-8000-000000000000')
    await expect(page.getByTestId('detalle-error')).toBeVisible()
    await expect(page.getByTestId('detalle-error').getByRole('link', { name: 'Volver' })).toHaveAttribute('href', '/recruiting/candidatos')
  })

  test('un id que no es UUID responde 404 sin llegar al backend', async ({ page, monitor }) => {
    monitor.permitir(/^404 GET \/recruiting\/candidatos\/no-es-un-uuid/)
    const r = await page.goto('/recruiting/candidatos/no-es-un-uuid')
    expect(r?.status()).toBe(404)
  })
})
