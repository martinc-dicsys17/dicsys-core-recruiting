// Pruebas de las reglas puras del Dashboard de Recruiting (filtros ↔ URL, período, formatos y textos), sin navegador.
// Ejecutar desde frontend-vue/:  node --test tests/dashboard_metricas.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'

import {
  cambiarAnio,
  cambiarTipo,
  claveDePeriodo,
  etiquetaMes,
  filtrosDesdeQuery,
  filtrosPorDefecto,
  formatoDias,
  formatoPorcentaje,
  hayFiltrosElegidos,
  opcionesAnio,
  opcionesNumero,
  parametrosApi,
  queryDesdeFiltros,
  resumenFiltros,
  vistaDesdeQuery,
} from '../src/modules/recruiting/dashboard/filtros.ts'
import {
  anchoBarra,
  detalleCancelacion,
  detallePostulaciones,
  esMayorCaida,
  mensajeMayorCaida,
  notasCierre,
  textoTransicion,
} from '../src/modules/recruiting/dashboard/presentacion.ts'

const HOY = new Date(2026, 10, 26) // 26 de noviembre de 2026

test('sin período en la URL abre el mes actual, sin área ni seniority y en la vista operativa', () => {
  assert.deepEqual(filtrosDesdeQuery({}, HOY), { tipo: 'mes', anio: 2026, numero: 11, area: '', seniority: '' })
  assert.equal(vistaDesdeQuery({}), 'operativa')
  assert.equal(hayFiltrosElegidos(filtrosPorDefecto(HOY), HOY), false)
})

test('lee un período concreto: mes, trimestre y año', () => {
  assert.deepEqual(filtrosDesdeQuery({ periodo: '2025-03' }, HOY), { tipo: 'mes', anio: 2025, numero: 3, area: '', seniority: '' })
  assert.deepEqual(filtrosDesdeQuery({ periodo: '2026-t4' }, HOY).numero, 4)
  assert.equal(filtrosDesdeQuery({ periodo: '2026-T4' }, HOY).tipo, 'trimestre')
  assert.deepEqual(filtrosDesdeQuery({ periodo: '2024' }, HOY), { tipo: 'anio', anio: 2024, numero: null, area: '', seniority: '' })
})

test('un período mal formado vuelve al mes actual', () => {
  for (const periodo of ['2026-13', '2026-00', '2026-T5', 'noviembre', '1999', '']) {
    assert.equal(claveDePeriodo(filtrosDesdeQuery({ periodo }, HOY)), '2026-11', periodo)
  }
})

test('la URL lleva siempre el período y el resto solo si se eligió; la API no recibe la vista', () => {
  const filtros = { tipo: 'trimestre', anio: 2026, numero: 4, area: 'Operaciones / IT', seniority: 'Senior' }
  assert.deepEqual(queryDesdeFiltros(filtros, 'gerencial'), {
    periodo: '2026-T4',
    area: 'Operaciones / IT',
    seniority: 'Senior',
    vista: 'gerencial',
  })
  assert.deepEqual(queryDesdeFiltros(filtrosPorDefecto(HOY), 'operativa'), { periodo: '2026-11' })
  assert.equal(parametrosApi(filtros), 'periodo=2026-T4&area=Operaciones+%2F+IT&seniority=Senior')
  // ida y vuelta: lo que se comparte es lo que se ve
  assert.deepEqual(filtrosDesdeQuery(queryDesdeFiltros(filtros, 'gerencial'), HOY), filtros)
  assert.equal(vistaDesdeQuery(queryDesdeFiltros(filtros, 'gerencial')), 'gerencial')
})

test('cambiar el tipo de período conserva el año y elige el mes o trimestre actual (o el último de un año pasado)', () => {
  const noviembre = filtrosPorDefecto(HOY)
  assert.equal(claveDePeriodo(cambiarTipo(noviembre, 'trimestre', HOY)), '2026-T4')
  assert.equal(claveDePeriodo(cambiarTipo(noviembre, 'anio', HOY)), '2026')
  const anio2025 = { ...noviembre, tipo: 'anio', anio: 2025, numero: null }
  assert.equal(claveDePeriodo(cambiarTipo(anio2025, 'mes', HOY)), '2025-12')
  assert.equal(claveDePeriodo(cambiarTipo(anio2025, 'trimestre', HOY)), '2025-T4')
})

test('al volver al año en curso, un mes que todavía no llegó pasa al actual', () => {
  const diciembre2025 = { tipo: 'mes', anio: 2025, numero: 12, area: 'X', seniority: '' }
  assert.equal(claveDePeriodo(cambiarAnio(diciembre2025, 2026, HOY)), '2026-11')
  assert.equal(cambiarAnio(diciembre2025, 2026, HOY).area, 'X')
  assert.equal(claveDePeriodo(cambiarAnio({ ...diciembre2025, numero: 3 }, 2026, HOY)), '2026-03')
})

test('opciones de mes, trimestre y año', () => {
  assert.equal(opcionesNumero('mes', 2026, HOY).length, 11)
  assert.equal(opcionesNumero('mes', 2025, HOY).at(-1).etiqueta, 'Diciembre')
  assert.deepEqual(opcionesNumero('trimestre', 2026, HOY).map((o) => o.etiqueta), [
    '1.º trimestre',
    '2.º trimestre',
    '3.º trimestre',
    '4.º trimestre',
  ])
  assert.deepEqual(opcionesNumero('anio', 2026, HOY), [])
  // un enlace compartido con diciembre del año en curso: el combo lo muestra igual
  assert.equal(opcionesNumero('mes', 2026, HOY, 12).at(-1).etiqueta, 'Diciembre')
  assert.equal(opcionesNumero('mes', 2026, HOY, 3).length, 11)
  assert.deepEqual(opcionesAnio([2024, 2025, 2026], 2022, HOY), [2026, 2025, 2024, 2022])
})

test('sin datos no es cero: null se muestra «Sin datos» y 0 como 0', () => {
  assert.equal(formatoPorcentaje(null), 'Sin datos')
  assert.equal(formatoPorcentaje(0), '0 %')
  assert.equal(formatoPorcentaje(66.7), '66,7 %')
  assert.equal(formatoDias(null), 'Sin datos')
  assert.equal(formatoDias(30.5), '30,5 días')
  assert.equal(formatoDias(1), '1 día')
})

test('etiquetas de mes y resumen de los filtros aplicados', () => {
  assert.equal(etiquetaMes('2026-11'), 'Nov')
  assert.equal(etiquetaMes('2026-11', true), 'Noviembre de 2026')
  assert.equal(resumenFiltros('Noviembre de 2026', null, null), 'Noviembre de 2026 · Todas las áreas · Todos los seniorities')
  assert.equal(resumenFiltros('Año 2026', 'Administracion', 'Senior'), 'Año 2026 · Administracion · Seniority Senior')
})

const etapa = (clave, nombre, cantidad, extra = {}) => ({
  clave,
  nombre,
  descripcion: '',
  cantidad,
  porcentaje_del_inicio: null,
  conversion_desde_anterior: null,
  perdida_desde_anterior: null,
  perdidas_desde_anterior: null,
  ...extra,
})

test('textos del embudo: transición, mayor caída y etapa anterior vacía', () => {
  const ofertas = etapa('ofertas', 'Ofertas', 1, {
    conversion_desde_anterior: 33.3,
    perdida_desde_anterior: 66.7,
    perdidas_desde_anterior: 2,
  })
  assert.equal(textoTransicion(etapa('postulados', 'Postulados', 4)), null)
  assert.equal(textoTransicion(ofertas), '33,3 % avanza · se pierden 2 (66,7 %)')
  assert.equal(
    textoTransicion(etapa('ingresos', 'Ingresos', 0, { perdidas_desde_anterior: 0 })),
    'Sin datos: la etapa anterior no tiene postulaciones',
  )
  const embudo = { mayor_caida: { desde: 'Entrevistas', hasta: 'Ofertas', perdida_porcentaje: 66.7, perdidas: 2 } }
  assert.equal(
    mensajeMayorCaida(embudo),
    'La mayor pérdida está entre Entrevistas y Ofertas: se pierde el 66,7 % (2 postulaciones).',
  )
  assert.equal(esMayorCaida(embudo, ofertas), true)
  assert.equal(mensajeMayorCaida({ mayor_caida: null }), null)
})

test('ancho de barra: proporcional, visible si es positiva y cero sin base', () => {
  assert.equal(anchoBarra(3, 4), 75)
  assert.equal(anchoBarra(1, 1000), 1.5)
  assert.equal(anchoBarra(0, 4), 0)
  assert.equal(anchoBarra(2, 0), 0)
})

const datos = (parcial) => ({
  tiempo_cierre: { ganadas_sin_registro_de_cierre: 0, cierres_inconsistentes: 0, ...parcial.tiempo_cierre },
  cancelacion: { busquedas_abiertas: 0, canceladas: 0, suspendidas: 0, ...parcial.cancelacion },
  embudo: { postulaciones: 0, conversion_disponible: true, etapas: [], ...parcial.embudo },
})

test('detalles de cancelación, postulaciones y notas del cierre', () => {
  assert.equal(detalleCancelacion(datos({})), 'No se abrieron búsquedas en el período')
  assert.equal(
    detalleCancelacion(datos({ cancelacion: { busquedas_abiertas: 5, canceladas: 2, suspendidas: 1 } })),
    '3 de 5 búsquedas abiertas en el período: 2 canceladas y 1 suspendida',
  )
  assert.equal(detallePostulaciones(datos({})), 'No hubo postulaciones en el período')
  assert.equal(
    detallePostulaciones(datos({ embudo: { postulaciones: 3, conversion_disponible: false } })),
    'Conversión no disponible: falta el historial de movimientos',
  )
  assert.equal(
    detallePostulaciones(
      datos({ embudo: { postulaciones: 4, etapas: [etapa('ingresos', 'Ingresos', 1, { porcentaje_del_inicio: 25 })] } }),
    ),
    '1 llegó a Ingreso (25 %)',
  )
  assert.deepEqual(notasCierre(datos({})), [])
  assert.equal(notasCierre(datos({ tiempo_cierre: { ganadas_sin_registro_de_cierre: 2 } })).length, 1)
})
