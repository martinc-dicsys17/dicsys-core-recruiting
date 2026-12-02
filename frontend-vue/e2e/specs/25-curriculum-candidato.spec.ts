import { readFileSync } from 'node:fs'
import path from 'node:path'

import { estadoDe, expect, semilla, test } from '../fixtures'

/**
 * Generar Currícula desde la ficha: el botón va inmediatamente a la izquierda de «Agregar a Blacklist», el backend arma
 * el PDF y el navegador lo descarga con el nombre del candidato; si el backend falla se avisa sin descargar nada.
 */
test.use({ storageState: estadoDe('autorizado') })

const ir = async (page: import('@playwright/test').Page, id: string) => {
  await page.goto(`/recruiting/candidatos/${id}`)
  await expect(page.getByTestId('detalle-nombre')).toBeVisible()
}

test.describe('Generar Currícula', () => {
  test('el botón está inmediatamente a la izquierda de Agregar a Blacklist', async ({ page }) => {
    await ir(page, semilla().candidatos.completo!.id)
    const generar = page.getByTestId('generar-curriculum')
    await expect(generar).toHaveText('Generar Currícula')
    await page.evaluate(() => document.fonts.ready) // medir con la fuente final: antes los botones cambian de ancho
    // La cabecera termina de acomodarse después de pintar (fuente, datos de la ficha): se mide hasta que quede quieta
    await expect(async () => {
      const [a, b] = [await generar.boundingBox(), await page.locator('#btn-agregar-blacklist').boundingBox()]
      expect(a && b).toBeTruthy()
      expect(a!.x + a!.width).toBeLessThanOrEqual(b!.x)
      expect(b!.x - (a!.x + a!.width)).toBeLessThan(16) // pegado: solo la separación entre botones
      expect(Math.abs(a!.y - b!.y)).toBeLessThan(2)
    }).toPass({ timeout: 5_000 })
    // y los tres botones de siempre siguen
    await expect(page.getByTestId('editar')).toBeVisible()
    await expect(page.getByTestId('volver')).toBeVisible()
  })

  test('descarga un PDF con el nombre del candidato y no modifica nada', async ({ page, monitor }) => {
    const c = semilla().candidatos.completo!
    await ir(page, c.id)
    const descarga = page.waitForEvent('download')
    await page.getByTestId('generar-curriculum').click()
    const archivo = await descarga
    expect(archivo.suggestedFilename()).toBe('Curriculum - Camila Completa.pdf')
    const ruta = path.join(import.meta.dirname, '..', '.salida', 'curriculum-camila-completa.pdf')
    await archivo.saveAs(ruta)
    const bytes = readFileSync(ruta)
    expect(bytes.subarray(0, 5).toString('latin1')).toBe('%PDF-')
    expect(bytes.length).toBeGreaterThan(5_000)
    await expect(page.getByTestId('generar-curriculum')).toBeEnabled()
    // Es solo una lectura: ninguna mutación hacia el backend
    expect(monitor.mutacionesDe(/api\/v1\/recruiting/)).toEqual([])
  })

  test('si el backend falla muestra el aviso y no descarga', async ({ page, monitor }) => {
    monitor.permitir(/^500 GET \/api\/v1\/recruiting\/candidatos\/[^/]+\/curriculum/)
    await ir(page, semilla().candidatos.completo!.id)
    await page.route('**/api/v1/recruiting/candidatos/*/curriculum', (ruta) =>
      ruta.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'No se pudo generar la currícula. Intentá nuevamente' }),
      }),
    )
    let descargas = 0
    page.on('download', () => descargas++)
    await page.getByTestId('generar-curriculum').click()
    await expect(page.getByRole('status').filter({ hasText: 'No se pudo generar la currícula' })).toBeVisible()
    await expect(page.getByTestId('generar-curriculum')).toBeEnabled()
    expect(descargas).toBe(0)
  })
})
