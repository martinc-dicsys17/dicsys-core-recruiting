// Pruebas de las reglas puras del Dashboard de Recruiting (filtros ↔ URL, período, formatos y textos), sin navegador.
// Ejecutar desde frontend-vue/:  node --test tests/dashboard_metricas.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'

import {
  agrupacionDesdeTexto,
  claveArea,
  claveDePeriodo,
  etiquetaMes,
  etiquetasEje,
  filtrosDesdeQuery,
  filtrosPorDefecto,
  formatoDias,
  formatoPorcentaje,
  hayFiltrosElegidos,
  opcionesAnio,
  opcionesArea,
  opcionesParte,
  parteDesdeValor,
  parametrosApi,
  permiteAgrupar,
  queryDesdeFiltros,
  resumenFiltros,
  valorParte,
} from '../src/modules/recruiting/dashboard/filtros.ts'
import {
  anchoBarra,
  COLOR_ETAPA,
  COLORES_CONVERSION,
  COLORES_VOLUMEN,
  detalleCancelacion,
  detalleIngresos,
  detalleOfertas,
  detallePostulaciones,
  esMayorCaida,
  mensajeMayorCaida,
  notasCierre,
  puntosIngresos,
  serieCierre,
  seriesConversion,
  seriesPostulacionesPorEtapa,
  seriesVolumen,
  textoTransicion,
  totalCerradas,
  totalIngresos,
} from '../src/modules/recruiting/dashboard/presentacion.ts'
import { COLOR } from '../src/modules/recruiting/dashboard/paleta.ts'

const HOY = new Date(2026, 10, 26) // 26 de noviembre de 2026
const filtro = (mes, anio, area = '', seniority = '', trimestre = null, agrupacion = 'mes') => ({ mes, trimestre, anio, area, seniority, agrupacion })
const trimestral = (trimestre, anio, area = '', seniority = '') => filtro(null, anio, area, seniority, trimestre)

test('sin período en la URL abre el mes actual, sin área ni seniority', () => {
  assert.deepEqual(filtrosDesdeQuery({}, HOY), filtro(11, 2026))
  assert.equal(hayFiltrosElegidos(filtrosPorDefecto(HOY), HOY), false)
})

test('mes y año con «Todos»: las cuatro combinaciones van y vuelven de la URL', () => {
  const casos = [
    ['2026-11', filtro(11, 2026)], // noviembre de 2026
    ['2026', filtro(null, 2026)], // todo 2026
    ['todos-11', filtro(11, null)], // todos los noviembres
    ['todos', filtro(null, null)], // todo el historial
  ]
  for (const [periodo, esperado] of casos) {
    assert.deepEqual(filtrosDesdeQuery({ periodo }, HOY), esperado, periodo)
    assert.equal(claveDePeriodo(esperado), periodo)
  }
  assert.deepEqual(filtrosDesdeQuery({ periodo: 'TODOS-03' }, HOY), filtro(3, null))
  assert.equal(hayFiltrosElegidos(filtro(null, null), HOY), true)
})

test('los cuatro trimestres van y vuelven de la URL, de un año o de todos', () => {
  for (const n of [1, 2, 3, 4]) {
    assert.deepEqual(filtrosDesdeQuery({ periodo: `2026-T${n}` }, HOY), trimestral(n, 2026), `2026-T${n}`)
    assert.deepEqual(filtrosDesdeQuery({ periodo: `todos-t${n}` }, HOY), trimestral(n, null), `todos-t${n}`)
    assert.equal(claveDePeriodo(trimestral(n, 2026)), `2026-T${n}`)
    assert.equal(claveDePeriodo(trimestral(n, null)), `todos-T${n}`)
  }
  const compartida = trimestral(4, 2025, 'Administracion', 'Senior')
  const query = queryDesdeFiltros(compartida)
  assert.deepEqual(query, { periodo: '2025-T4', area: 'Administracion', seniority: 'Senior' })
  assert.deepEqual(filtrosDesdeQuery(query, HOY), compartida)
  assert.equal(parametrosApi(compartida), 'periodo=2025-T4&area=Administracion&seniority=Senior')
  assert.equal(hayFiltrosElegidos(trimestral(4, 2026), HOY), true)
})

test('un período mal formado vuelve al mes actual', () => {
  for (const periodo of ['2026-13', '2026-00', '2026-T5', 'noviembre', '1999', '', 'todos-13', 'todo']) {
    assert.equal(claveDePeriodo(filtrosDesdeQuery({ periodo }, HOY)), '2026-11', periodo)
  }
})

test('la URL lleva siempre el período y el resto solo si se eligió; la API recibe lo mismo', () => {
  const filtros = filtro(11, null, 'Operaciones / IT', 'Semi Senior')
  assert.deepEqual(queryDesdeFiltros(filtros), {
    periodo: 'todos-11',
    area: 'Operaciones / IT',
    seniority: 'Semi Senior',
  })
  assert.deepEqual(queryDesdeFiltros(filtrosPorDefecto(HOY)), { periodo: '2026-11' })
  // un enlace anterior con `vista` se ignora: no forma parte de los filtros
  assert.deepEqual(queryDesdeFiltros(filtrosDesdeQuery({ periodo: '2026-11', vista: 'gerencial' }, HOY)), { periodo: '2026-11' })
  assert.equal(parametrosApi(filtros), 'periodo=todos-11&area=Operaciones+%2F+IT&seniority=Semi+Senior')
  // ida y vuelta: lo que se comparte es lo que se ve
  assert.deepEqual(filtrosDesdeQuery(queryDesdeFiltros(filtros), HOY), filtros)
})

test('el combo «Mes o trimestre»: Todos los meses, los 12 meses siempre y los 4 trimestres', () => {
  const [todos, meses, trimestres] = opcionesParte()
  assert.deepEqual(todos.opciones, [{ valor: null, etiqueta: 'Todos los meses' }])
  assert.equal(meses.opciones.length, 12)
  assert.deepEqual(meses.opciones.at(-1), { valor: 'M12', etiqueta: 'Diciembre' })
  assert.deepEqual(trimestres.opciones.map((o) => o.etiqueta), ['T1 (Ene a Mar)', 'T2 (Abr a Jun)', 'T3 (Jul a Sep)', 'T4 (Oct a Dic)'])
  // el valor del combo y los filtros: mes y trimestre son excluyentes
  assert.equal(valorParte(filtro(11, 2026)), 'M11')
  assert.equal(valorParte(trimestral(3, 2026)), 'T3')
  assert.equal(valorParte(filtro(null, 2026)), null)
  assert.deepEqual(parteDesdeValor('T2'), { mes: null, trimestre: 2 })
  assert.deepEqual(parteDesdeValor('M7'), { mes: 7, trimestre: null })
  assert.deepEqual(parteDesdeValor(null), { mes: null, trimestre: null })
})

test('el combo de año ofrece «Todos los años», los años con datos, el actual y el elegido', () => {
  assert.deepEqual(
    opcionesAnio([2021, 2022, 2023, 2024, 2025, 2026], 2026, HOY).map((o) => o.etiqueta),
    ['Todos los años', '2026', '2025', '2024', '2023', '2022', '2021'],
  )
  assert.deepEqual(opcionesAnio([2024, 2025, 2026], 2019, HOY).map((o) => o.valor), [null, 2026, 2025, 2024, 2019])
  assert.deepEqual(opcionesAnio([], null, HOY).map((o) => o.valor), [null, 2026])
})

test('combo de área: «Todas las áreas» primero y un enlace con otra escritura no repite el área', () => {
  const areas = ['Administracion', 'Operaciones / IT']
  assert.equal(claveArea('  Administración  '), 'administracion')
  assert.deepEqual(opcionesArea(areas, '').opciones.map((o) => o.etiqueta), ['Todas las áreas', ...areas])
  assert.equal(opcionesArea(areas, '').valor, '')
  const variante = opcionesArea(areas, 'operaciones  / it')
  assert.equal(variante.opciones.length, 3)
  assert.equal(variante.valor, 'Operaciones / IT')
  // un área que no está (sin búsquedas visibles) se muestra igual para que el enlace se entienda
  const ajena = opcionesArea(areas, 'Comercial')
  assert.deepEqual(ajena.opciones.map((o) => o.valor), ['', 'Comercial', ...areas])
  assert.equal(ajena.valor, 'Comercial')
  assert.deepEqual(opcionesArea([], '').opciones, [{ valor: '', etiqueta: 'Todas las áreas' }])
})

test('sin datos no es cero: null se muestra «Sin datos» y 0 como 0', () => {
  assert.equal(formatoPorcentaje(null), 'Sin datos')
  assert.equal(formatoPorcentaje(0), '0,0 %')
  assert.equal(formatoPorcentaje(80), '80,0 %')
  assert.equal(formatoPorcentaje(66.7), '66,7 %')
  assert.equal(formatoDias(null), 'Sin datos')
  // tiempos en días enteros
  assert.equal(formatoDias(30.5), '31 días')
  assert.equal(formatoDias(12.4), '12 días')
  assert.equal(formatoDias(0.6), '1 día')
  assert.equal(formatoDias(1), '1 día')
})

test('el eje rotula con el año cuando el período abarca varios años', () => {
  assert.deepEqual(etiquetasEje(['2026-10', '2026-11']), ['Oct', 'Nov'])
  assert.deepEqual(etiquetasEje(['2024-11', '2025-11', '2026-11']), ['Nov 2024', 'Nov 2025', 'Nov 2026'])
  const historial = ['2025-11', '2025-12', ...Array.from({ length: 11 }, (_, i) => `2026-${String(i + 1).padStart(2, '0')}`)]
  const eje = etiquetasEje(historial)
  assert.deepEqual([eje[0], eje[1], eje[2], eje[3]], ['Nov 2025', '', 'Ene 2026', ''])
})

test('etiquetas de mes y resumen de los filtros aplicados', () => {
  assert.equal(etiquetaMes('2026-11'), 'Nov')
  assert.equal(etiquetaMes('2026-11', true), 'Noviembre de 2026')
  assert.equal(resumenFiltros('Noviembre de 2026', null, null), 'Noviembre de 2026 · Todas las áreas · Todos los seniorities')
  assert.equal(resumenFiltros('Año 2026', 'Administracion', 'Senior'), 'Año 2026 · Administracion · Seniority Senior')
  assert.equal(resumenFiltros('Todo el historial', null, null), 'Todo el historial · Todas las áreas · Todos los seniorities')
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
  // Más postulaciones que en la etapa anterior (datos históricos): se muestra la conversión real, sin pérdida
  assert.equal(
    textoTransicion(etapa('ingresos', 'Ingresos', 3, { conversion_desde_anterior: 300 })),
    '300,0 % · más que en la etapa anterior (ver aviso)',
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
    '1 llegó a Ingreso (25,0 %)',
  )
  assert.deepEqual(notasCierre(datos({})), [])
  assert.equal(notasCierre(datos({ tiempo_cierre: { ganadas_sin_registro_de_cierre: 2 } })).length, 1)
})

const mes = (m, postulados, entrevistas, ofertas, ingresos) => ({ mes: m, postulados, entrevistas, ofertas, ingresos })

test('evolución del embudo: tasas de paso por mes y «Sin datos» sin base (nunca 0 inventado)', () => {
  const datos = {
    embudo: { evolucion: [mes('2026-10', 10, 8, 4, 2), mes('2026-11', 3, 0, 0, 0), mes('2026-12', 0, 0, 0, 0)] },
  }
  const { meses, series } = seriesConversion(datos)
  assert.deepEqual(meses, ['2026-10', '2026-11', '2026-12'])
  assert.deepEqual(series.map((s) => s.nombre), ['Postulados → Entrevistas', 'Entrevistas → Ofertas', 'Ofertas → Ingresos'])
  assert.deepEqual(series[0].valores, [80, 0, null])
  assert.deepEqual(series[1].valores, [50, null, null])
  assert.deepEqual(series[2].valores, [50, null, null])
})

test('evolución del cierre, volumen e ingresos por mes', () => {
  const cierre = serieCierre({ tiempo_cierre: { evolucion: [{ mes: '2026-10', promedio_dias: 12.5 }, { mes: '2026-11', promedio_dias: null }] } })
  assert.deepEqual(cierre.series[0].valores, [12.5, null])
  const gerencial = {
    volumen: [{ mes: '2026-10', abiertas: 5, cerradas: 2, canceladas: 1, suspendidas: 3 }],
    ingresos: [{ mes: '2026-10', ingresos: 3 }],
  }
  const volumen = seriesVolumen(gerencial)
  assert.deepEqual(volumen.series.map((s) => s.valores), [[5], [2], [1], [3]])
  assert.equal(volumen.series[2].nombre, 'Canceladas (mes de apertura)')
  // las suspendidas son una categoría aparte, con su propio color: no se mezclan con las canceladas
  assert.equal(volumen.series[3].nombre, 'Suspendidas (mes de apertura)')
  assert.notEqual(volumen.series[2].color, volumen.series[3].color)
  assert.deepEqual(puntosIngresos(gerencial), [{ mes: '2026-10', valor: 3, detalle: ['Octubre de 2026: 3 ingresos'] }])
})

test('postulaciones por mes: una serie por etapa con los números del embudo y el color de cada etapa', () => {
  const datos = { embudo: { evolucion: [mes('2026-10', 10, 8, 4, 2), mes('2026-11', 3, 0, 0, 0)] } }
  const { meses, series } = seriesPostulacionesPorEtapa(datos)
  assert.deepEqual(meses, ['2026-10', '2026-11'])
  assert.deepEqual(series.map((s) => s.nombre), ['Postulados', 'Entrevistas', 'Ofertas', 'Ingresos'])
  assert.deepEqual(series.map((s) => s.valores), [[10, 3], [8, 0], [4, 0], [2, 0]])
  assert.deepEqual(series.map((s) => s.color), [COLOR_ETAPA.postulados, COLOR_ETAPA.entrevistas, COLOR_ETAPA.ofertas, COLOR_ETAPA.ingresos])
})

test('totales del Manager: ingresos y cerradas suman lo que manda el backend, sin inventar', () => {
  const g = {
    volumen: [{ mes: '2026-10', abiertas: 5, cerradas: 2, canceladas: 1 }, { mes: '2026-11', abiertas: 1, cerradas: 1, canceladas: 0 }],
    ingresos: [{ mes: '2026-10', ingresos: 3 }, { mes: '2026-11', ingresos: 0 }],
  }
  assert.equal(totalIngresos(g), 3)
  assert.equal(totalCerradas(g), 3)
  assert.equal(detalleIngresos(g), 'En 1 mes del período')
  assert.equal(detalleIngresos({ ingresos: [{ mes: '2026-11', ingresos: 0 }] }), 'Nadie pasó a Ingreso en el período')
  assert.equal(detalleIngresos({ ingresos: [{ mes: '2026-11', ingresos: 2 }] }), 'Personas que pasaron a Ingreso')
  assert.equal(totalIngresos({ ingresos: [] }), 0)
})

test('paleta: cada entidad tiene su color de Design-Tokens y es el mismo en todos los gráficos', () => {
  assert.equal(COLOR_ETAPA.postulados, '#0967d2') // azul de marca
  assert.equal(new Set(Object.values(COLOR_ETAPA)).size, 4)
  // Ingresos y Cerradas son la misma entidad de resultado: mismo verde
  assert.equal(COLORES_VOLUMEN.cerradas, COLOR_ETAPA.ingresos)
  // las mismas de la tarjeta de cancelación: canceladas naranja oscuro y suspendidas naranja
  assert.equal(COLORES_VOLUMEN.canceladas, COLOR.naranjaOscuro)
  assert.equal(COLORES_VOLUMEN.suspendidas, COLOR.naranja)
  // cada tasa de paso lleva el color de la etapa a la que se llega
  assert.deepEqual([...COLORES_CONVERSION], [COLOR_ETAPA.entrevistas, COLOR_ETAPA.ofertas, COLOR_ETAPA.ingresos])
  assert.equal(serieCierre({ tiempo_cierre: { evolucion: [] } }).series[0].color, COLOR.violeta)
})

test('la agrupación de las evoluciones viaja en la URL solo si no es la mensual', () => {
  assert.equal(agrupacionDesdeTexto('trimestre'), 'trimestre')
  assert.equal(agrupacionDesdeTexto('ANIO'), 'anio')
  for (const invalida of ['', 'semana', 'x']) assert.equal(agrupacionDesdeTexto(invalida), 'mes', invalida)
  const trimestral = filtro(null, 2026, '', '', null, 'trimestre')
  assert.deepEqual(queryDesdeFiltros(trimestral), { periodo: '2026', agrupacion: 'trimestre' })
  assert.equal(parametrosApi(trimestral), 'periodo=2026&agrupacion=trimestre')
  assert.deepEqual(filtrosDesdeQuery(queryDesdeFiltros(trimestral), HOY), trimestral)
  assert.deepEqual(queryDesdeFiltros(filtro(11, 2026)), { periodo: '2026-11' })
  assert.equal(hayFiltrosElegidos(trimestral, HOY), true)
  // con un solo mes elegido no hay evolución que agrupar
  assert.equal(permiteAgrupar(filtro(11, 2026)), false)
  for (const f of [filtro(null, 2026), filtro(11, null), filtro(null, null), filtro(null, 2026, '', '', 4)]) assert.equal(permiteAgrupar(f), true)
})

test('etiquetas de los trimestres y los años en los ejes y los detalles', () => {
  assert.equal(etiquetaMes('2026-T4'), 'T4')
  assert.equal(etiquetaMes('2026-T4', true), '4.º trimestre de 2026')
  assert.equal(etiquetaMes('2025', true), '2025')
  assert.deepEqual(etiquetasEje(['2026-T1', '2026-T2']), ['T1', 'T2'])
  assert.deepEqual(etiquetasEje(['2025-T4', '2026-T1']), ['T4 2025', 'T1 2026'])
  assert.deepEqual(etiquetasEje(['2024', '2025', '2026']), ['2024', '2025', '2026'])
})

test('detalle de la aceptación de ofertas: base, pendientes y rechazadas; sin ofertas, el motivo', () => {
  const ofertas = (parcial) => ({ aceptacion_ofertas: { disponible: true, tasa: 50, motivo_no_disponible: null, ...parcial } })
  assert.equal(
    detalleOfertas(ofertas({ ofertas_realizadas: 5, ofertas_aceptadas: 3, ofertas_pendientes: 1, ofertas_rechazadas: 1 })),
    '3 aceptadas de 5 enviadas · 1 pendiente · 1 rechazada',
  )
  assert.equal(
    detalleOfertas(ofertas({ disponible: false, tasa: null, ofertas_realizadas: 0, motivo_no_disponible: 'No hay ofertas enviadas en el período con estos filtros.' })),
    'No hay ofertas enviadas en el período con estos filtros.',
  )
})
