// Nombre del archivo de la currícula según el Content-Disposition del backend, sin navegador.
// Ejecutar desde frontend-vue/:  node --test tests/curriculum_descarga.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'

import { nombreDeContentDisposition } from '../src/modules/recruiting/candidato-detalle/presentacion.ts'

test('usa filename* (UTF-8) con las tildes del candidato', () => {
  const encabezado = `attachment; filename="Curriculum - Jose Munoz.pdf"; filename*=UTF-8''Curriculum%20-%20Jos%C3%A9%20Mu%C3%B1oz.pdf`
  assert.equal(nombreDeContentDisposition(encabezado), 'Curriculum - José Muñoz.pdf')
})

test('sin filename* usa filename', () => {
  assert.equal(nombreDeContentDisposition('attachment; filename="Curriculum - Ana Lopez.pdf"'), 'Curriculum - Ana Lopez.pdf')
})

test('un filename* mal codificado cae en filename', () => {
  assert.equal(
    nombreDeContentDisposition(`attachment; filename="Curriculum - Ana.pdf"; filename*=UTF-8''%E0%A4%A`),
    'Curriculum - Ana.pdf',
  )
})

test('sin encabezado o sin nombre devuelve null', () => {
  assert.equal(nombreDeContentDisposition(null), null)
  assert.equal(nombreDeContentDisposition('attachment'), null)
})
