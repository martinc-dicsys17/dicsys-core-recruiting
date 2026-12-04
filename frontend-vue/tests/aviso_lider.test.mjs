// Pruebas del bloque «aviso al líder» del modal Mover Etapa (qué texto se muestra según lo que informa el backend), sin navegador.
// Ejecutar desde frontend-vue/:  node --test tests/aviso_lider.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'

import {
  bloqueAvisoLider,
  ETAPA_ENTREVISTA_LIDER,
  TEXTO_AVISO_ENVIO,
  TEXTO_CONSULTANDO,
  TEXTO_ERROR_CONSULTA,
  TEXTO_LIDER_AMBIGUO,
  TEXTO_SIN_LIDER,
  textoNoEnCatalogo,
  textoSinEmail,
} from '../src/modules/recruiting/pipeline/avisoLider.ts'

const LISTO = { cargando: false, error: false }

test('con líder y email: muestra nombre, email y que se le enviará un mail', () => {
  const aviso = { estado: 'con_email', lider_nombre: 'tadeo', lider_email: 'tadeo.ratner@dicsys.ai' }
  assert.deepEqual(bloqueAvisoLider(ETAPA_ENTREVISTA_LIDER, aviso, LISTO), {
    tipo: 'envio',
    lider: 'tadeo',
    email: 'tadeo.ratner@dicsys.ai',
    mensaje: 'Se le enviará un email al líder avisándole que el candidato pasa a su entrevista.',
  })
  assert.equal(TEXTO_AVISO_ENVIO, 'Se le enviará un email al líder avisándole que el candidato pasa a su entrevista.')
})

test('sin líder asignado: advertencia, no se envía', () => {
  const aviso = { estado: 'sin_lider', lider_nombre: null, lider_email: null }
  assert.deepEqual(bloqueAvisoLider(ETAPA_ENTREVISTA_LIDER, aviso, LISTO), {
    tipo: 'advertencia',
    mensaje: 'Esta búsqueda no tiene líder asignado. No se enviará email.',
  })
  assert.equal(TEXTO_SIN_LIDER, 'Esta búsqueda no tiene líder asignado. No se enviará email.')
})

test('líder sin email: advertencia con su nombre, no se envía', () => {
  const aviso = { estado: 'sin_email', lider_nombre: 'Marta Gil', lider_email: null }
  assert.deepEqual(bloqueAvisoLider(ETAPA_ENTREVISTA_LIDER, aviso, LISTO), {
    tipo: 'advertencia',
    mensaje: 'Marta Gil no tiene email cargado. No se enviará email.',
  })
  assert.equal(textoSinEmail('X'), 'X no tiene email cargado. No se enviará email.')
})

test('líder que no está en el catálogo: advertencia con el nombre, no se envía', () => {
  const aviso = { estado: 'no_en_catalogo', lider_nombre: 'Nadie Gomez', lider_email: null }
  assert.deepEqual(bloqueAvisoLider(ETAPA_ENTREVISTA_LIDER, aviso, LISTO), {
    tipo: 'advertencia',
    mensaje: 'Nadie Gomez no está en el catálogo de líderes. No se enviará email.',
  })
  assert.equal(textoNoEnCatalogo('X'), 'X no está en el catálogo de líderes. No se enviará email.')
})

test('líder ambiguo: advertencia, no se envía', () => {
  const aviso = { estado: 'ambiguo', lider_nombre: 'tadeo', lider_email: null }
  assert.deepEqual(bloqueAvisoLider(ETAPA_ENTREVISTA_LIDER, aviso, LISTO), {
    tipo: 'advertencia',
    mensaje: 'Hay más de un líder con ese nombre. No se enviará email.',
  })
  assert.equal(TEXTO_LIDER_AMBIGUO, 'Hay más de un líder con ese nombre. No se enviará email.')
})

test('con cualquier otra etapa el bloque no aparece, tenga o no líder', () => {
  const aviso = { estado: 'con_email', lider_nombre: 'tadeo', lider_email: 'tadeo@dicsys.ai' }
  for (const etapa of ['Screening', 'Entrevista RRHH', 'Validación Administración', 'Entrevista Cliente', 'Oferta', '', null, undefined]) {
    assert.equal(bloqueAvisoLider(etapa, aviso, LISTO), null, String(etapa))
  }
})

test('mientras consulta o si la consulta falla, avisa sin afirmar que se enviará', () => {
  assert.deepEqual(bloqueAvisoLider(ETAPA_ENTREVISTA_LIDER, null, { cargando: true, error: false }), {
    tipo: 'consultando',
    mensaje: TEXTO_CONSULTANDO,
  })
  assert.deepEqual(bloqueAvisoLider(ETAPA_ENTREVISTA_LIDER, null, { cargando: false, error: true }), {
    tipo: 'advertencia',
    mensaje: TEXTO_ERROR_CONSULTA,
  })
})
