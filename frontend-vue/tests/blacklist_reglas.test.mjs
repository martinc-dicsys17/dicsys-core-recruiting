// Pruebas de las reglas puras de Blacklist (ficha del candidato y pantalla Blacklist), sin navegador.
// Ejecutar desde frontend-vue/:  node --test tests/blacklist_reglas.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'

import { fechaLocalIso, formatearFecha, personaDesdeApi } from '../src/modules/recruiting/blacklist/presentacion.ts'
import { mensajeEmailExistente } from '../src/modules/recruiting/candidatos/cv.ts'
import {
  destinoGrillaTrasBloqueo,
  formatoFechaBlacklist,
  motivoBlacklistValido,
} from '../src/modules/recruiting/candidato-detalle/presentacion.ts'

const ZONA = 'America/Argentina/Cordoba'

// ---- Ficha: motivo obligatorio ----

const MOTIVOS = [
  { id: 1, motivo: 'Conducta inapropiada' },
  { id: 2, motivo: 'Datos falsos en el CV' },
]

test('sin motivo elegido no se puede confirmar', () => {
  assert.equal(motivoBlacklistValido(null, MOTIVOS), false)
})

test('un motivo del catálogo cargado habilita la confirmación', () => {
  assert.equal(motivoBlacklistValido(2, MOTIVOS), true)
})

test('un motivo que no está en el catálogo, o sin catálogo cargado, no habilita', () => {
  assert.equal(motivoBlacklistValido(9, MOTIVOS), false)
  assert.equal(motivoBlacklistValido(1, undefined), false)
})

// ---- Ficha: fecha del movimiento ----

test('la fecha UTC del backend se muestra en hora local con día, mes, año y hora', () => {
  assert.equal(formatoFechaBlacklist('2026-11-25T17:30:00', ZONA), '25/11/2026 14:30')
})

test('acepta fechas con microsegundos y con zona explícita', () => {
  assert.equal(formatoFechaBlacklist('2026-11-25T17:30:00.123456', ZONA), '25/11/2026 14:30')
  assert.equal(formatoFechaBlacklist('2026-11-25T17:30:00Z', ZONA), '25/11/2026 14:30')
})

test('sin fecha o con una inválida no muestra nada', () => {
  assert.equal(formatoFechaBlacklist(null, ZONA), '')
  assert.equal(formatoFechaBlacklist('no-es-fecha', ZONA), '')
})

// ---- Pantalla Blacklist: datos del backend ----

const ITEM = {
  id: 'c1',
  codigo: 'C-1001',
  nombre: 'Jose',
  apellido: 'Perez',
  dni: '30111222',
  email: 'jose@example.com',
  telefono: null,
  motivo_blacklist_id: 2,
  motivo_blacklist: 'Datos falsos en el CV',
  blacklist_date: '2026-11-25T17:30:00',
}

test('el candidato del backend se adapta a la persona de la grilla', () => {
  assert.deepEqual(personaDesdeApi(ITEM, ZONA), {
    id: 'c1',
    nombre: 'Jose',
    apellido: 'Perez',
    documento: '30111222',
    email: 'jose@example.com',
    telefono: '',
    motivo: 'Datos falsos en el CV',
    motivoId: 2,
    fechaAlta: '2026-11-25',
  })
})

test('un ingreso de madrugada en UTC es del día anterior en Argentina', () => {
  assert.equal(fechaLocalIso('2026-11-25T02:30:00', ZONA), '2026-11-24')
})

test('sin motivo ni fecha: textos por defecto, sin romper el formato', () => {
  const persona = personaDesdeApi({ ...ITEM, motivo_blacklist: null, motivo_blacklist_id: null, blacklist_date: null }, ZONA)
  assert.equal(persona.motivo, 'Sin motivo')
  assert.equal(persona.fechaAlta, '')
  assert.equal(formatearFecha(persona.fechaAlta), 'Sin fecha')
})

// ---- Ficha: a qué grilla se vuelve después de bloquear ----

const ORIGEN = 'http://localhost'

test('desde la grilla con filtros y página: vuelve a esa misma grilla, con el aviso', () => {
  const referente = `${ORIGEN}/v2/recruiting/candidatos?page=2&limit=20&busqueda=perez&seniority=Senior`
  assert.equal(
    destinoGrillaTrasBloqueo(undefined, referente, ORIGEN),
    '/recruiting/candidatos?page=2&limit=20&busqueda=perez&seniority=Senior&aviso=blacklist',
  )
})

test('?volver= a la grilla tiene prioridad sobre la página anterior', () => {
  assert.equal(
    destinoGrillaTrasBloqueo('/recruiting/candidatos?page=3&limit=50', `${ORIGEN}/v2/recruiting/candidatos?page=1`, ORIGEN),
    '/recruiting/candidatos?page=3&limit=50&aviso=blacklist',
  )
})

test('ficha abierta directamente, desde otra pantalla o desde otro sitio: grilla general', () => {
  const general = '/recruiting/candidatos?aviso=blacklist'
  assert.equal(destinoGrillaTrasBloqueo(undefined, '', ORIGEN), general)
  assert.equal(destinoGrillaTrasBloqueo('/recruiting/oportunidades/1', `${ORIGEN}/v2/recruiting/blacklist`, ORIGEN), general)
  assert.equal(destinoGrillaTrasBloqueo(undefined, 'https://otro.example/recruiting/candidatos?page=2', ORIGEN), general)
  // La ficha de otro candidato no es la grilla
  assert.equal(destinoGrillaTrasBloqueo(undefined, `${ORIGEN}/v2/recruiting/candidatos/abc`, ORIGEN), general)
})

test('no arrastra la acción de abrir la carga de CV', () => {
  assert.equal(
    destinoGrillaTrasBloqueo(undefined, `${ORIGEN}/v2/recruiting/candidatos?accion=cargar-cv&page=1`, ORIGEN),
    '/recruiting/candidatos?page=1&aviso=blacklist',
  )
})

// ---- Carga de CV: el aviso de Blacklist no se confunde con un duplicado ----

test('el 409 de un candidato en Blacklist se muestra tal cual; el de un duplicado sigue resumido', () => {
  const blacklist = 'El candidato con el email ana@example.com está en Blacklist: no se cargó el CV ni se modificó su ficha.'
  assert.equal(mensajeEmailExistente(blacklist, 409), null)
  assert.equal(
    mensajeEmailExistente('Ya existe un candidato registrado con este email: ana@example.com', 409),
    'El candidato ya se encuentra registrado con el email ana@example.com.',
  )
})
