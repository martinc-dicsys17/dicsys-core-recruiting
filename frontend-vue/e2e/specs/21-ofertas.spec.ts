import path from 'node:path'

import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { estadoDe, expect, SALIDA, semilla, test } from '../fixtures'

/**
 * Ofertas laborales: registrar la oferta desde el Pipeline de la búsqueda (modal «Registrar oferta»), marcarla Aceptada
 * o Rechazada, ver el historial y que el embudo del Dashboard Gerencial cuente solo las ofertas registradas (no a quien
 * llegó a la etapa Oferta). Los datos se crean con el backend dentro de la prueba; EXTERNOS no puede operar.
 */
const SUFIJO = Date.now().toString(36)
const TITULO = `Ofertas E2E ${SUFIJO}`
const CAPTURAS = path.join(SALIDA, 'capturas-ofertas')

interface Creado {
  id: string
}
interface Oferta {
  id: string
  estado: string
  fecha_envio: string
  fecha_respuesta: string | null
  registrado_por: string | null
}

let api: ClienteApi
let busqueda: Creado
const cands: Record<string, { id: string; nombre: string }> = {}

const etapa = (cand: string, cuerpo: Record<string, unknown>) =>
  api.put(`/recruiting/oportunidades/${busqueda.id}/candidatos/${cand}/etapa`, cuerpo)

test.beforeAll(async () => {
  api = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
  busqueda = await api.post<Creado>('/recruiting/oportunidades', {
    cliente: 'Cliente Ofertas E2E',
    titulo: TITULO,
    estado: 'Abierta',
    seniority: 'Senior',
    modalidad: 'Remoto',
    vacantes: 1,
    skills: [],
    habilidades: [],
    skills_deseadas: [],
  })
  for (const [clave, nombre] of [
    ['acepta', 'Acepta'],
    ['rechaza', 'Rechaza'],
    ['historico', 'Historico'],
    ['sinregistro', 'SinRegistro'],
  ] as const) {
    const apellido = `${nombre}${SUFIJO}`
    const c = await api.post<{ id: string }>('/recruiting/candidatos', {
      nombre: 'Ofer',
      apellido,
      email: `ofer.${clave}.${SUFIJO}@example.com`,
      telefono: '+5493515550188',
      seniority: 'Senior',
    })
    cands[clave] = { id: c.id, nombre: `Ofer ${apellido}` }
    // Los cuatro llegan a la etapa Oferta del Pipeline; «sinregistro» nunca tendrá una oferta registrada
    await etapa(c.id, { etapa_actual: 'Oferta', estado: 'En proceso' })
  }
})

const fila = (page: Page, clave: string) => page.getByTestId('fila-candidato').filter({ hasText: cands[clave]!.nombre })
const ofertasDe = (clave: string) =>
  api.get<Oferta[]>(`/recruiting/oportunidades/${busqueda.id}/candidatos/${cands[clave]!.id}/ofertas`)

async function abrirPipeline(page: Page): Promise<void> {
  await page.goto(`/recruiting/oportunidades/${busqueda.id}/pipeline`)
  await expect(page.getByTestId('pipeline-titulo')).toHaveText(TITULO)
}

test.describe('registrar y responder desde el Pipeline', () => {
  test.use({ storageState: estadoDe('autorizado') })

  test('registrar una oferta: queda Pendiente, con quien la registró, y se ve en la fila', async ({ page }) => {
    await abrirPipeline(page)
    await expect(fila(page, 'acepta').getByTestId('oferta-fila')).toHaveCount(0)

    await fila(page, 'acepta').getByTestId('ofertas').click()
    const modal = page.getByTestId('modal-ofertas')
    await expect(modal).toContainText(cands.acepta!.nombre)
    await expect(modal).toContainText(TITULO)
    await expect(page.getByTestId('oferta-estado-actual')).toHaveText('Sin oferta registrada')
    await expect(modal.getByLabel('Estado inicial')).toHaveValue('Pendiente')
    await page.screenshot({ path: path.join(CAPTURAS, 'modal-registrar.png') })

    await page.getByTestId('confirmar-oferta').click()
    await expect(page.getByTestId('toast')).toContainText('Quedó Pendiente de respuesta')
    await expect(page.getByTestId('oferta-estado-actual')).toHaveText('Pendiente')
    await expect(page.getByTestId('oferta-historial').locator('li')).toHaveCount(1)
    await expect(page.getByTestId('oferta-responder')).toBeVisible()

    const [oferta] = await ofertasDe('acepta')
    expect(oferta!.estado).toBe('Pendiente')
    expect(oferta!.registrado_por).toBe(semilla().usuarios.autorizado.email)

    await page.keyboard.press('Escape')
    await expect(fila(page, 'acepta').getByTestId('oferta-fila')).toHaveText('Oferta: Pendiente')
  })

  test('no se puede registrar una segunda oferta mientras hay una Pendiente (backend)', async () => {
    const ruta = `/recruiting/oportunidades/${busqueda.id}/candidatos/${cands.acepta!.id}/ofertas`
    expect((await api.pedir('POST', ruta, { fecha_envio: hoy() }, [409])).estado).toBe(409)
  })

  test('aceptar una oferta con su fecha de respuesta y consultar el historial', async ({ page }) => {
    await abrirPipeline(page)
    await fila(page, 'acepta').getByTestId('ofertas').click()
    await page.getByTestId('oferta-aceptada').check()
    await page.getByTestId('confirmar-respuesta').click()
    await expect(page.getByTestId('toast')).toContainText('La oferta quedó aceptada')
    await expect(page.getByTestId('oferta-estado-actual')).toHaveText('Aceptada')
    await expect(page.getByTestId('oferta-historial')).toContainText('respondida el')
    // Respondida: se puede registrar otra (el historial conserva la anterior)
    await expect(page.getByTestId('oferta-registrar')).toBeVisible()
    await page.screenshot({ path: path.join(CAPTURAS, 'modal-historial.png') })

    const [oferta] = await ofertasDe('acepta')
    expect(oferta!.estado).toBe('Aceptada')
    expect(oferta!.fecha_respuesta).toBe(hoy())
  })

  test('rechazar una oferta', async ({ page }) => {
    await abrirPipeline(page)
    await fila(page, 'rechaza').getByTestId('ofertas').click()
    await page.getByTestId('confirmar-oferta').click()
    await expect(page.getByTestId('oferta-responder')).toBeVisible()
    await page.getByTestId('oferta-rechazada').check()
    await page.getByTestId('confirmar-respuesta').click()
    await expect(page.getByTestId('oferta-estado-actual')).toHaveText('Rechazada')
    expect((await ofertasDe('rechaza'))[0]!.estado).toBe('Rechazada')
  })

  test('la fecha de respuesta anterior al envío se avisa y no se puede confirmar', async ({ page }) => {
    await abrirPipeline(page)
    await fila(page, 'historico').getByTestId('ofertas').click()
    await page.getByTestId('confirmar-oferta').click()
    await expect(page.getByTestId('oferta-responder')).toBeVisible()
    await page.getByTestId('oferta-fecha-respuesta').fill('2000-01-01')
    await expect(page.getByTestId('oferta-error')).toContainText('anterior al envío')
    await expect(page.getByTestId('confirmar-respuesta')).toBeDisabled()
    // Se deja sin responder para el embudo: Pendiente
  })
})

test.describe('EXTERNOS', () => {
  test('no registra ni consulta ofertas', async () => {
    const e = semilla().usuarios.externo
    const externo = await ClienteApi.ingresar(e.email, e.password)
    const ruta = `/recruiting/oportunidades/${busqueda.id}/candidatos/${cands.historico!.id}/ofertas`
    expect((await externo.pedir('POST', ruta, { fecha_envio: hoy() }, [403, 404])).estado).toBeGreaterThanOrEqual(403)
    expect((await externo.pedir('GET', `/recruiting/oportunidades/${busqueda.id}/ofertas`, undefined, [403, 404])).estado).toBeGreaterThanOrEqual(403)
  })
})

test.describe('embudo del Dashboard Gerencial', () => {
  test.use({ storageState: estadoDe('admin') })

  test('cuenta solo las ofertas registradas, con su desglose, y avisa de las históricas sin registro', async ({ page }) => {
    const mes = hoy().slice(0, 7)
    const r = await page.request.get(`/api/v1/recruiting/dashboard/metricas?periodo=${mes}&seniority=Senior`)
    expect(r.status()).toBe(200)
    const api = (await r.json()) as {
      embudo: {
        etapas: { clave: string; cantidad: number }[]
        ofertas_desglose: { pendientes: number; aceptadas: number; rechazadas: number }
        ofertas_historicas_sin_registro: number
        advertencias: string[]
      }
    }
    const cantidad = (clave: string) => api.embudo.etapas.find((e) => e.clave === clave)!.cantidad
    // «sinregistro» llegó a la etapa Oferta pero no tiene oferta registrada: no cuenta y se avisa como histórica
    expect(cantidad('ofertas')).toBeGreaterThanOrEqual(2)
    expect(api.embudo.ofertas_historicas_sin_registro).toBeGreaterThanOrEqual(1)
    expect(api.embudo.ofertas_desglose.aceptadas).toBeGreaterThanOrEqual(1)
    expect(api.embudo.ofertas_desglose.rechazadas).toBeGreaterThanOrEqual(1)

    await page.goto(`/recruiting/dashboard?periodo=${mes}&seniority=Senior`)
    await expect(page.getByTestId('embudo')).toBeVisible()
    await expect(page.getByTestId('embudo-cantidad-ofertas')).toHaveText(String(cantidad('ofertas')))
    await expect(page.getByTestId('embudo-ofertas-desglose')).toContainText('aceptadas')
    await expect(page.getByTestId('embudo-resumen')).toBeVisible()
    await expect(page.getByTestId('embudo-advertencias')).toContainText('sin tener una oferta registrada')
    await page.getByTestId('panel-embudo').scrollIntoViewIfNeeded()
    await page.getByTestId('panel-embudo').screenshot({ path: path.join(CAPTURAS, 'embudo.png') })
  })
})

const hoy = (): string => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
