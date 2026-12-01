// Pruebas de los motivos de un cambio de estado de una búsqueda (suspender, cancelar, cierre anticipado), sin navegador.
// Ejecutar desde frontend-vue/:  node --test tests/motivos_estado.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'

import {
  CATEGORIAS_MOTIVO,
  ESTADOS_CON_MOTIVO,
  etiquetaCategoria,
  pideMotivo,
} from '../src/modules/recruiting/busquedas/motivos.ts'

test('las categorías son las seis que acepta el backend, con sus claves sin tildes', () => {
  assert.deepEqual(
    CATEGORIAS_MOTIVO.map((c) => c.valor),
    ['decision_cliente', 'cambio_prioridades', 'presupuesto', 'cubierta_otro_medio', 'decision_recruiting', 'otros'],
  )
  for (const c of CATEGORIAS_MOTIVO) assert.match(c.valor, /^[a-z_]+$/)
})

test('cada categoría tiene su etiqueta en castellano y una desconocida no inventa nada', () => {
  assert.equal(etiquetaCategoria('decision_cliente'), 'Decisión del cliente o área solicitante')
  assert.equal(etiquetaCategoria('cubierta_otro_medio'), 'Posición cubierta por otro medio')
  assert.equal(etiquetaCategoria('otros'), 'Otros')
  assert.equal(etiquetaCategoria('no_existe'), '')
  assert.equal(etiquetaCategoria(null), '')
})

test('suspender y cancelar piden motivo; reabrir y el resto de los estados no', () => {
  assert.deepEqual([...ESTADOS_CON_MOTIVO], ['Suspendida', 'Cancelada'])
  assert.equal(pideMotivo('Suspendida'), true)
  assert.equal(pideMotivo('Cancelada'), true)
  for (const estado of ['Abierta', 'Pre-ingreso', 'Ganada']) assert.equal(pideMotivo(estado), false)
})
