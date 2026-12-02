import type { Page } from '@playwright/test'

import { ADMIN, ClienteApi } from '../api'
import { crearPdf, textoCv } from '../archivos'
import {
  ALTO_ENCABEZADO,
  ANCHO_LATERAL,
  X_DERECHA,
  X_PRINCIPAL,
  enLateral,
  entre,
  esperarDisenoBase,
  esperarPuestoPrincipal,
  generar,
  posicion,
  puestoDeLaFicha,
  subirCv,
} from '../curricula'
import { estadoDe, expect, semilla, test } from '../fixtures'
import { abrirGrilla, candidatoEnBase } from '../helpers'
import { type PdfAnalizado, renglon, renglonesCon } from '../pdf'
import { sql } from '../stack'

/**
 * Currícula armada desde el CV real: se sube un CV de prueba por la carga individual (como lo hace un reclutador), se
 * genera la currícula desde la ficha y se analiza el PDF descargado contra el diseño pedido (referencia
 * cv_fmc_2026.pdf): encabezado con degradado, nombre y «CURRICULUM»; columna lateral gris con contacto, conocimientos,
 * formación complementaria e idiomas; columna principal blanca con perfil técnico, experiencia (la más reciente
 * primero, período a la derecha) y formación; pie con nombre y número de página. Sin datos sensibles ni secciones
 * vacías. Las imágenes de cada página quedan adjuntas al informe para revisarlas a ojo.
 */
test.use({ storageState: estadoDe('autorizado') })
test.describe.configure({ mode: 'serial' })

const EMAIL_COMPLETO = 'valeria.sosa.e2e@example.com'
const CV_COMPLETO = [
  'Valeria Sosa',
  'Analista de Datos',
  `Email: ${EMAIL_COMPLETO}`,
  'Telefono: +5493515552001',
  'DNI: 31.456.789',
  'Fecha de nacimiento: 12/04/1989',
  'PERFIL',
  'Analista de datos con foco en calidad de la información y tableros de gestión.',
  'EXPERIENCIA LABORAL',
  'Data Analyst | Mercado Andino S.A.',
  '03/2022 - Actualidad',
  '- Modelado de datos y tableros de ventas.',
  '- Automatización de reportes mensuales.',
  'Analista Junior | Consultora Delta',
  '01/2019 - 02/2022',
  '- Limpieza y validación de datos de clientes.',
  'FORMACIÓN ACADÉMICA',
  'Universidad Nacional de Rosario',
  'Licenciatura en Estadística',
  '2012 - 2018',
  'CURSOS Y CERTIFICACIONES',
  'Certificado en Modelado Dimensional',
  'IDIOMAS',
  'Inglés (B2)',
  'Portugués - Básico',
  'CONOCIMIENTOS TÉCNICOS',
  'Lenguajes: Python, R',
  'Herramientas: Tableau, Looker Studio',
  'PRETENSIÓN SALARIAL: 2.100.000',
]

const EMAIL_MINIMO = 'martin.paz.e2e@example.com'

test.describe('Currícula desde el CV subido', () => {
  test('CV completo: lleva su experiencia, formación, cursos e idiomas con el diseño de la referencia', async ({ page }, info) => {
    const id = await subirCv(page, 'cv-valeria-sosa.pdf', CV_COMPLETO, EMAIL_COMPLETO)
    const pdf = await generar(page, id, 'Curriculum - Valeria Sosa.pdf', info)
    esperarDisenoBase(pdf, 'Valeria Sosa')

    // Columna principal: perfil técnico, experiencia y formación, en ese orden
    for (const seccion of ['PERFIL TÉCNICO', 'EXPERIENCIA LABORAL', 'FORMACIÓN PROFESIONAL']) {
      expect(renglon(pdf, seccion).x0, seccion).toBeGreaterThan(X_PRINCIPAL)
    }
    expect(posicion(pdf, 'PERFIL TÉCNICO')).toBeLessThan(posicion(pdf, 'EXPERIENCIA LABORAL'))
    expect(posicion(pdf, 'EXPERIENCIA LABORAL')).toBeLessThan(posicion(pdf, 'FORMACIÓN PROFESIONAL'))
    // El puesto de la ficha encabeza el perfil; «Analista de Datos» (título del CV) es su traducción y no se repite
    const puesto = puestoDeLaFicha(EMAIL_COMPLETO)
    esperarPuestoPrincipal(pdf, puesto)
    const resumen = 'Analista de datos con foco en calidad de la información y tableros de gestión.'
    expect(pdf.texto).toContain(resumen)
    expect(entre(pdf, 'PERFIL TÉCNICO', resumen)).not.toContain('Analista de Datos')

    // Experiencia real del CV, la más reciente primero, con el período alineado a la derecha de la empresa
    const empresa = renglon(pdf, 'MERCADO ANDINO S.A.')
    const periodo = renglon(pdf, '03/2022 - Actualidad')
    expect(empresa.x0).toBeGreaterThan(X_PRINCIPAL)
    expect(periodo.x1).toBeGreaterThan(X_DERECHA - 4)
    expect(Math.abs(periodo.y0 - empresa.y0)).toBeLessThan(4)
    expect(posicion(pdf, 'MERCADO ANDINO S.A.')).toBeLessThan(posicion(pdf, 'CONSULTORA DELTA'))
    for (const esperado of [
      'Data Analyst',
      'Modelado de datos y tableros de ventas.',
      'Automatización de reportes mensuales.',
      'Analista Junior',
      '01/2019 - 02/2022',
      'Limpieza y validación de datos de clientes.',
      // Formación
      'Universidad Nacional de Rosario',
      'Licenciatura en Estadística',
      '2012 - 2018',
    ]) {
      expect(pdf.texto, esperado).toContain(esperado)
    }

    // Columna lateral: conocimientos, formación complementaria e idiomas
    for (const lateral of ['CONOCIMIENTOS', 'COMPLEMENTARIA', 'IDIOMAS', 'Inglés (B2)', 'Portugués - Básico', 'Tableau', EMAIL_COMPLETO]) {
      expect(renglon(pdf, lateral).x1, lateral).toBeLessThan(ANCHO_LATERAL)
    }
    expect(pdf.texto).toContain('Certificado en Modelado Dimensional')
    expect(renglon(pdf, 'Certificado en Modelado').x1).toBeLessThan(ANCHO_LATERAL)

    // Sin datos sensibles del CV ni duplicados
    for (const prohibido of ['31.456.789', '12/04/1989', 'nacimiento', 'DNI', '2.100.000', 'PRETENSIÓN']) {
      expect(pdf.texto, prohibido).not.toContain(prohibido)
    }
    expect(renglonesCon(pdf, 'MERCADO ANDINO S.A.')).toHaveLength(1)
  })

  test('CV mínimo: sale con lo que tiene y sin secciones vacías', async ({ page }, info) => {
    const lineas = textoCv({ nombre: 'Martin', apellido: 'Paz', email: EMAIL_MINIMO, puesto: 'Backend Developer', skills: ['Python', 'Django'] })
    const id = await subirCv(page, 'cv-martin-paz.pdf', lineas, EMAIL_MINIMO)
    const pdf = await generar(page, id, 'Curriculum - Martin Paz.pdf', info)
    esperarDisenoBase(pdf, 'Martin Paz')
    expect(pdf.paginas).toBe(1)
    expect(renglon(pdf, 'PERFIL TÉCNICO').x0).toBeGreaterThan(X_PRINCIPAL)
    expect(pdf.texto).toContain('Desarrollador con experiencia en proyectos de software.')
    expect(pdf.texto).toContain('Python')
    for (const vacia of ['EXPERIENCIA LABORAL', 'FORMACIÓN PROFESIONAL', 'IDIOMAS', 'COMPLEMENTARIA']) {
      expect(pdf.texto, vacia).not.toContain(vacia)
    }
  })

  test('sin CV adjunto: sale con la ficha y el mismo diseño', async ({ page }, info) => {
    const c = semilla().candidatos.completo!
    const pdf = await generar(page, c.id, 'Curriculum - Camila Completa.pdf', info)
    esperarDisenoBase(pdf, 'Camila Completa')
    expect(pdf.texto).not.toContain('EXPERIENCIA LABORAL')
  })
})

test.describe('Currícula desde el CV subido: casos simples', () => {
  test('CV en inglés: arma las mismas secciones, en castellano, sin mezclar datos de otro candidato', async ({ page }, info) => {
    const email = 'lucas.ferreyra.e2e@example.com'
    const id = await subirCv(page, 'cv-lucas-ferreyra.pdf', [
      'Lucas Ferreyra',
      'Software Engineer',
      `Email: ${email}`,
      'Phone: +5493515553001',
      'SUMMARY',
      'Software engineer focused on backend services and cloud infrastructure.',
      'WORK EXPERIENCE',
      'Backend Engineer at Nubeteca',
      'January 2021 - Present',
      '- Design of REST APIs for payment services.',
      'Junior Developer at Pampa Software',
      'March 2018 - December 2020',
      '- Maintenance of internal web applications.',
      'EDUCATION',
      'Universidad Tecnologica Nacional',
      'Systems Engineering',
      '2014 - 2020',
      'CERTIFICATIONS',
      'AWS Certified Cloud Practitioner',
      'LANGUAGES',
      'Spanish (Native)',
      'English (C1)',
    ], email)
    // El ejemplo del pedido: puesto en Recruiting «Desarrollador Backend», título del CV «Software Engineer»
    const admin = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
    await admin.put(`/recruiting/candidatos/${id}`, { headline: 'Desarrollador Backend' })
    const pdf = await generar(page, id, 'Curriculum - Lucas Ferreyra.pdf', info)
    esperarDisenoBase(pdf, 'Lucas Ferreyra')
    for (const esperado of [
      'PERFIL TÉCNICO', 'Software engineer focused on backend services and cloud infrastructure.',
      'EXPERIENCIA LABORAL', 'NUBETECA', 'Backend Engineer', 'January 2021 - Present', 'PAMPA SOFTWARE',
      'FORMACIÓN PROFESIONAL', 'Universidad Tecnologica Nacional', 'Systems Engineering',
      'AWS Certified Cloud Practitioner', 'IDIOMAS', 'English (C1)',
    ]) {
      expect(pdf.texto, esperado).toContain(esperado)
    }
    expect(posicion(pdf, 'NUBETECA')).toBeLessThan(posicion(pdf, 'PAMPA SOFTWARE'))
    // El puesto de la ficha encabeza el perfil y «Software Engineer» (título equivalente del CV) no se repite
    expect(puestoDeLaFicha(email)).toBe('Desarrollador Backend')
    esperarPuestoPrincipal(pdf, 'Desarrollador Backend')
    expect(entre(pdf, 'PERFIL TÉCNICO', 'Software engineer focused')).not.toContain('Software Engineer')
    // Nada de los candidatos anteriores de este archivo
    for (const ajeno of ['Valeria', 'MERCADO ANDINO', 'Rosario', 'Martin Paz']) {
      expect(pdf.texto, ajeno).not.toContain(ajeno)
    }
  })

  test('experiencias en orden cronológico en el CV: la currícula muestra primero la más reciente', async ({ page }, info) => {
    const email = 'paula.ibarra.e2e@example.com'
    const id = await subirCv(page, 'cv-paula-ibarra.pdf', [
      'Paula Ibarra',
      'Contadora',
      `Email: ${email}`,
      'Telefono: +5493515554001',
      'EXPERIENCIA',
      'Analista Contable | Estudio Norte',
      '2015 - 2018',
      '- Liquidación de impuestos y conciliaciones bancarias.',
      'Contadora Senior | Grupo Litoral S.A.',
      '2019 - Actualidad',
      '- Cierre de balances y reportes a dirección.',
      'FORMACIÓN',
      'Universidad Nacional del Litoral',
      'Contador Público',
      '2009 - 2014',
    ], email)
    // Puesto en Recruiting distinto del título del CV: el puesto encabeza y «Contadora» queda como complemento
    const admin = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
    await admin.put(`/recruiting/candidatos/${id}`, { headline: 'Analista Contable' })
    const pdf = await generar(page, id, 'Curriculum - Paula Ibarra.pdf', info)
    esperarDisenoBase(pdf, 'Paula Ibarra')
    esperarPuestoPrincipal(pdf, 'Analista Contable')
    expect(posicion(pdf, 'Contadora')).toBeLessThan(posicion(pdf, 'EXPERIENCIA LABORAL'))
    expect(posicion(pdf, 'GRUPO LITORAL S.A.')).toBeLessThan(posicion(pdf, 'ESTUDIO NORTE'))
    expect(pdf.texto).toContain('Contadora Senior')
    expect(Math.abs(renglon(pdf, '2019 - Actualidad').y0 - renglon(pdf, 'GRUPO LITORAL S.A.').y0)).toBeLessThan(4)
  })

  test('mucha experiencia: varias páginas, cada una con encabezado y pie', async ({ page }, info) => {
    const email = 'ramiro.vega.e2e@example.com'
    const empleos = Array.from({ length: 8 }, (_, k) => [
      `Desarrollador Backend | Sistemas Numero ${k + 1}`, // «Empresa X» sería el rótulo «Empresa: X»
      `${2023 - 2 * k} - ${2024 - 2 * k}`,
      '- Desarrollo y mantenimiento de servicios de integración con sistemas externos.',
      '- Diseño de procesos batch de conciliación y reportes para el área de finanzas.',
      '- Revisión de código, documentación técnica y acompañamiento de perfiles junior.',
    ]).flat()
    const lineas = ['Ramiro Vega', 'Desarrollador Backend', `Email: ${email}`, 'EXPERIENCIA', ...empleos]
    const id = await subirCv(page, 'cv-ramiro-vega.pdf', lineas, email)
    const pdf = await generar(page, id, 'Curriculum - Ramiro Vega.pdf', info)
    esperarDisenoBase(pdf, 'Ramiro Vega')
    expect(pdf.paginas).toBeGreaterThanOrEqual(2)
    for (let p = 1; p <= pdf.paginas; p++) {
      const encabezado = renglonesCon(pdf, 'RAMIRO VEGA').filter((r) => r.pagina === p && r.y1 < ALTO_ENCABEZADO)
      expect(encabezado, `encabezado de la página ${p}`).toHaveLength(1)
    }
    // Las ocho experiencias, de la más reciente a la más antigua
    const orden = Array.from({ length: 8 }, (_, k) => posicion(pdf, `SISTEMAS NUMERO ${k + 1}`))
    expect(orden).toEqual([...orden].sort((a, b) => a - b))
  })

  test('al actualizar el CV, la currícula toma el CV nuevo', async ({ page, monitor }, info) => {
    monitor.permitir(/^409 POST \/recruiting\/candidatos\/cargar-cv/)
    const email = 'sofia.luna.e2e@example.com'
    const cv = (empresa: string) => [
      'Sofia Luna', 'Analista Funcional', `Email: ${email}`, 'EXPERIENCIA',
      `Analista Funcional | ${empresa}`, '2020 - Actualidad', '- Relevamiento de requerimientos.',
    ]
    const id = await subirCv(page, 'cv-sofia-v1.pdf', cv('Alfa Sistemas'), email)
    expect((await generar(page, id, 'Curriculum - Sofia Luna.pdf', info)).texto).toContain('ALFA SISTEMAS')

    await abrirGrilla(page)
    await page.getByTestId('abrir-carga-individual').click()
    await page.getByTestId('cv-individual-input').setInputFiles({ name: 'cv-sofia-v2.pdf', mimeType: 'application/pdf', buffer: crearPdf(cv('Beta Datos')) })
    await page.getByTestId('procesar-cv-individual').click()
    await page.getByTestId('actualizar-cv').click()
    await expect(page.getByText('Candidato actualizado con el nuevo CV.')).toBeVisible()

    const pdf = await generar(page, id, 'Curriculum - Sofia Luna.pdf', info)
    expect(pdf.texto).toContain('BETA DATOS')
    expect(pdf.texto).not.toContain('ALFA SISTEMAS')
  })

  test('mientras genera, el botón dice «Generando...» y no se puede volver a pedir', async ({ page }) => {
    const id = candidatoEnBase(EMAIL_COMPLETO, 'id')![0]!
    await page.goto(`/recruiting/candidatos/${id}`)
    await expect(page.getByTestId('detalle-nombre')).toBeVisible()
    let pedidos = 0
    await page.route('**/api/v1/recruiting/candidatos/*/curriculum', async (ruta) => {
      pedidos++
      await new Promise((r) => setTimeout(r, 1500))
      await ruta.continue()
    })
    const boton = page.getByTestId('generar-curriculum')
    const descarga = page.waitForEvent('download')
    await boton.click()
    await expect(boton).toHaveText('Generando...')
    await expect(boton).toBeDisabled()
    await boton.click({ force: true }) // un segundo clic no dispara otro pedido
    await descarga
    await expect(boton).toHaveText('Generar Currícula')
    await expect(boton).toBeEnabled()
    expect(pedidos).toBe(1)
  })
})

test.describe('Currícula: la experiencia sale del CV del candidato', () => {
  test('cada experiencia del CV con su empresa, puesto, período y tareas, aunque cambie el formato', async ({ page }, info) => {
    const email = 'ines.rios.e2e@example.com'
    const id = await subirCv(page, 'cv-ines-rios.pdf', [
      'Ines Rios',
      'Analista de Procesos',
      `Email: ${email}`,
      'EXPERIENCIA LABORAL',
      // con rótulos
      'Empresa: Logistica Austral',
      'Puesto: Analista de Procesos',
      'Marzo 2020 - Actual',
      '- Mapeo de procesos de distribucion y tableros de seguimiento.',
      '- Coordinacion con el area de compras para reducir tiempos de entrega',
      'en los centros de distribucion del interior.',
      // el período primero
      '03/2018 - 02/2020',
      'Transportes del Plata',
      'Analista Junior',
      '- Carga y control de ordenes de envio.',
      // puesto y período en el mismo renglón; empresa y lugar debajo
      'Soporte Tecnico   Ene. 2016 - Dic. 2017',
      'COOPERATIVA DEL OESTE',
      'Rosario, Argentina',
      '- Atencion de incidentes de usuarios.',
    ], email)
    const pdf = await generar(page, id, 'Curriculum - Ines Rios.pdf', info)
    esperarDisenoBase(pdf, 'Ines Rios')

    const experiencias = [
      { empresa: 'LOGISTICA AUSTRAL', puesto: 'Analista de Procesos', periodo: 'Marzo 2020 - Actual', tarea: 'Mapeo de procesos' },
      { empresa: 'TRANSPORTES DEL PLATA', puesto: 'Analista Junior', periodo: '03/2018 - 02/2020', tarea: 'Carga y control' },
      { empresa: 'COOPERATIVA DEL OESTE', puesto: 'Soporte Tecnico', periodo: 'Ene. 2016 - Dic. 2017', tarea: 'Atencion de incidentes' },
    ]
    for (const [k, e] of experiencias.entries()) {
      const empresa = renglon(pdf, e.empresa)
      expect(empresa.x0, e.empresa).toBeGreaterThan(X_PRINCIPAL)
      // el período a la derecha, a la altura de la empresa
      const periodo = renglon(pdf, e.periodo)
      expect(periodo.x1, e.periodo).toBeGreaterThan(X_DERECHA - 4)
      expect(Math.abs(periodo.y0 - empresa.y0), e.periodo).toBeLessThan(4)
      // el puesto debajo de la empresa y la tarea dentro de su experiencia (antes de la siguiente)
      const puestos = renglonesCon(pdf, e.puesto).filter((r) => r.x0 > X_PRINCIPAL && r.pagina * 10_000 + r.y0 > posicion(pdf, e.empresa))
      expect(puestos.length, e.puesto).toBeGreaterThan(0)
      expect(posicion(pdf, e.tarea), e.tarea).toBeGreaterThan(posicion(pdf, e.empresa))
      const siguiente = experiencias[k + 1]
      if (siguiente) expect(posicion(pdf, e.tarea), e.tarea).toBeLessThan(posicion(pdf, siguiente.empresa))
    }
    // Una tarea partida en dos renglones del CV es una sola viñeta; el lugar va como detalle de su experiencia
    expect(pdf.texto).toContain(
      'Coordinacion con el area de compras para reducir tiempos de entrega en los centros de distribucion del interior.',
    )
    expect(pdf.texto).toContain('Rosario, Argentina')
    // Los rótulos del CV no quedan como texto
    expect(pdf.texto).not.toContain('Empresa:')
    expect(pdf.texto).not.toContain('Puesto:')
  })

  test('sin fechas en el CV: muestra las tareas sin inventar empresa, puesto ni período', async ({ page }, info) => {
    const email = 'carla.mendez.e2e@example.com'
    const tareas = [
      'Trabaje en atencion al cliente y administracion de turnos en una clinica.',
      'Colabore en la carga de historias clinicas digitales.',
    ]
    const id = await subirCv(page, 'cv-carla-mendez.pdf', [
      'Carla Mendez', `Email: ${email}`, 'EXPERIENCIA', ...tareas,
      'FORMACION', 'Instituto Superior del Sur', 'Tecnicatura en Administracion',
    ], email)
    const pdf = await generar(page, id, 'Curriculum - Carla Mendez.pdf', info)
    esperarDisenoBase(pdf, 'Carla Mendez')
    // Entre «EXPERIENCIA LABORAL» y la formación están solo las tareas del CV: nada inventado
    expect(entre(pdf, 'EXPERIENCIA LABORAL', 'FORMACIÓN PROFESIONAL')).toBe(tareas.join(' '))
    expect(pdf.texto).toContain('Instituto Superior del Sur')
  })

  test('los proyectos del CV no se presentan como experiencia laboral', async ({ page }, info) => {
    const email = 'tomas.acosta.e2e@example.com'
    const id = await subirCv(page, 'cv-tomas-acosta.pdf', [
      'Tomas Acosta', 'Desarrollador Web', `Email: ${email}`,
      'EXPERIENCIA',
      'Desarrollador Web | Agencia Pixel',
      '2022 - Actualidad',
      '- Sitios institucionales para clientes.',
      'PROYECTOS',
      'Tienda Online Propia',
      '2021',
      '- Carrito de compras y pasarela de pagos.',
    ], email)
    const pdf = await generar(page, id, 'Curriculum - Tomas Acosta.pdf', info)
    esperarDisenoBase(pdf, 'Tomas Acosta')
    const experiencia = entre(pdf, 'EXPERIENCIA LABORAL', 'PROYECTOS')
    expect(experiencia).toContain('AGENCIA PIXEL')
    expect(experiencia).toContain('Sitios institucionales para clientes.')
    expect(experiencia).not.toContain('Tienda Online')
    const proyectos = entre(pdf, 'PROYECTOS')
    expect(proyectos).toContain('TIENDA ONLINE PROPIA')
    expect(proyectos).toContain('Carrito de compras y pasarela de pagos.')
  })

  test('un CV en Word (DOCX) también aporta su experiencia', async ({ page }, info) => {
    const email = 'diego.sanz.e2e@example.com'
    const id = await subirCv(page, 'cv-diego-sanz.docx', [
      'Diego Sanz', 'Administrador de Sistemas', `Email: ${email}`, 'Telefono: +5493515556001',
      'EXPERIENCIA LABORAL',
      'Administrador de Sistemas | Red Serrana S.R.L.',
      'Agosto 2019 - Actualidad',
      '- Administracion de servidores Linux y respaldos.',
      '- Monitoreo de la red de sucursales.',
      'FORMACIÓN',
      'Universidad Nacional de Cordoba',
      'Licenciatura en Ciencias de la Computacion',
      '2012 - 2018',
    ], email)
    const pdf = await generar(page, id, 'Curriculum - Diego Sanz.pdf', info)
    esperarDisenoBase(pdf, 'Diego Sanz')
    for (const esperado of [
      'RED SERRANA S.R.L.', 'Administrador de Sistemas', 'Agosto 2019 - Actualidad',
      'Administracion de servidores Linux y respaldos.', 'Monitoreo de la red de sucursales.',
      'Universidad Nacional de Cordoba', 'Licenciatura en Ciencias de la Computacion',
    ]) {
      expect(pdf.texto, esperado).toContain(esperado)
    }
    expect(Math.abs(renglon(pdf, 'Agosto 2019 - Actualidad').y0 - renglon(pdf, 'RED SERRANA S.R.L.').y0)).toBeLessThan(4)
  })

  test('cada candidato muestra solo la experiencia de su propio CV', async ({ page }, info) => {
    // Tomás e Inés ya tienen su CV cargado por las pruebas anteriores de este bloque
    const tomas = await generar(page, candidatoEnBase('tomas.acosta.e2e@example.com', 'id')![0]!, 'Curriculum - Tomas Acosta.pdf', info)
    const ines = await generar(page, candidatoEnBase('ines.rios.e2e@example.com', 'id')![0]!, 'Curriculum - Ines Rios.pdf', info)
    expect(tomas.texto).toContain('AGENCIA PIXEL')
    expect(ines.texto).toContain('LOGISTICA AUSTRAL')
    for (const ajena of ['LOGISTICA AUSTRAL', 'TRANSPORTES DEL PLATA', 'COOPERATIVA DEL OESTE']) {
      expect(tomas.texto, ajena).not.toContain(ajena)
    }
    expect(ines.texto).not.toContain('AGENCIA PIXEL')
  })
})

/** Las tecnologías que tiene guardadas la ficha del candidato. */
const skillsDeLaFicha = (email: string): string[] =>
  JSON.parse(sql(`select coalesce(skills, '[]'::jsonb) from recruiting_candidatos where lower(email)='${email}'`)[0]![0]!) as string[]

/** Categoría del catálogo de skills (o null). */
const categoriaDe = (skill: string): string | null =>
  sql(`select coalesce(categoria, '') from recruiting_skills where lower(nombre)=lower('${skill.replace(/'/g, "''")}')`)[0]?.[0] || null

/** Cada tecnología de la ficha está una sola vez en «Conocimientos técnicos», debajo de la categoría del catálogo. */
function esperarConocimientosDeLaFicha(pdf: PdfAnalizado, skills: string[]) {
  const titulo = renglon(pdf, 'CONOCIMIENTOS')
  expect(titulo.x1).toBeLessThan(ANCHO_LATERAL)
  for (const skill of skills) {
    const lineas = enLateral(pdf, skill)
    expect(lineas, `«${skill}» una vez en la columna lateral`).toHaveLength(1)
    const linea = lineas[0]!
    expect(linea.pagina * 10_000 + linea.y0, skill).toBeGreaterThan(titulo.pagina * 10_000 + titulo.y0)
    const categoria = categoriaDe(skill)
    if (categoria) expect(grupoDe(pdf, linea), skill).toBe(categoria)
  }
}

const OTRAS = 'Otras tecnologías'
let categoriasCatalogo: Set<string> | null = null

/** El rótulo de grupo de «Conocimientos técnicos» más cercano por encima del renglón (su categoría). */
function grupoDe(pdf: PdfAnalizado, linea: { pagina: number; y0: number }): string | null {
  categoriasCatalogo ??= new Set([...sql('select distinct categoria from recruiting_skills where categoria is not null').map((f) => f[0]!), OTRAS])
  const clave = (r: { pagina: number; y0: number }) => r.pagina * 10_000 + r.y0
  const rotulos = pdf.renglones.filter((r) => r.x1 < ANCHO_LATERAL && categoriasCatalogo!.has(r.texto) && clave(r) < clave(linea))
  return rotulos.sort((a, b) => clave(a) - clave(b)).at(-1)?.texto ?? null
}

test.describe('Currícula: los conocimientos salen de las tecnologías de la ficha', () => {
  const EMAIL_TEC = 'nicolas.prado.e2e@example.com'

  test('las tecnologías que la carga detecta en la experiencia del CV quedan en la ficha y forman los conocimientos', async ({ page }, info) => {
    // Las tecnologías están solo dentro de la experiencia: el CV no tiene una sección de conocimientos
    const id = await subirCv(page, 'cv-nicolas-prado.pdf', [
      'Nicolas Prado', 'Desarrollador Backend', `Email: ${EMAIL_TEC}`, 'Telefono: +5493515557001',
      'EXPERIENCIA LABORAL',
      'Desarrollador Backend | Servicios Cuyo S.A.',
      '2021 - Actualidad',
      '- Desarrollo de APIs con Django y PostgreSQL.',
      '- Despliegues con Docker y monitoreo de servicios.',
      'Desarrollador Junior | Estudio Andes',
      '2019 - 2020',
      '- Mantenimiento de scripts en Python.',
    ], EMAIL_TEC)
    const ficha = skillsDeLaFicha(EMAIL_TEC)
    for (const detectada of ['Django', 'PostgreSQL', 'Docker', 'Python']) {
      expect(ficha, `la carga del CV sumó ${detectada} a la ficha`).toContain(detectada)
    }
    const pdf = await generar(page, id, 'Curriculum - Nicolas Prado.pdf', info)
    esperarDisenoBase(pdf, 'Nicolas Prado')
    esperarConocimientosDeLaFicha(pdf, ficha)
    // La experiencia sigue siendo la del CV, con las tecnologías dentro de sus tareas
    expect(entre(pdf, 'EXPERIENCIA LABORAL')).toContain('Desarrollo de APIs con Django y PostgreSQL.')
  })

  test('una tecnología que se repite en el CV aparece una sola vez en los conocimientos', async ({ page }, info) => {
    const email = 'julieta.ortiz.e2e@example.com'
    const id = await subirCv(page, 'cv-julieta-ortiz.pdf', [
      'Julieta Ortiz', 'Desarrolladora Python', `Email: ${email}`,
      'EXPERIENCIA LABORAL',
      'Desarrolladora Python | Datos del Sur',
      '2020 - Actualidad',
      '- Procesos de datos en Python con PostgreSQL.',
      '- Servicios en Python para reportes.',
      'CONOCIMIENTOS TÉCNICOS',
      'Lenguajes: Python, SQL',
      'Bases de datos: PostgreSQL',
    ], email)
    const ficha = skillsDeLaFicha(email)
    expect(ficha).toEqual(expect.arrayContaining(['Python', 'PostgreSQL']))
    const pdf = await generar(page, id, 'Curriculum - Julieta Ortiz.pdf', info)
    esperarDisenoBase(pdf, 'Julieta Ortiz')
    esperarConocimientosDeLaFicha(pdf, ficha)
    expect(pdf.renglones.filter((r) => r.x1 < ANCHO_LATERAL && /Python/.test(r.texto))).toHaveLength(1)
    expect(pdf.renglones.filter((r) => r.x1 < ANCHO_LATERAL && /PostgreSQL/.test(r.texto))).toHaveLength(1)
  })

  test('si el reclutador suma o quita tecnologías en la ficha, la currícula usa las de la ficha', async ({ page }, info) => {
    const id = candidatoEnBase(EMAIL_TEC, 'id')![0]!
    const antes = skillsDeLaFicha(EMAIL_TEC)
    expect(antes).toContain('Docker')
    // Una tecnología del catálogo, con categoría, que la ficha todavía no tiene
    const lista = antes.map((s) => `'${s.replace(/'/g, "''")}'`).join(',')
    const [nueva] = sql(
      `select nombre from recruiting_skills where activo and categoria is not null and nombre not in (${lista}) ` +
        `and length(nombre) > 3 order by nombre limit 1`,
    )[0]!
    const despues = [...antes.filter((s) => s !== 'Docker'), nueva!]
    const admin = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
    await admin.put(`/recruiting/candidatos/${id}`, { skills: despues })
    expect(skillsDeLaFicha(EMAIL_TEC)).toEqual(expect.arrayContaining(despues))
    expect(skillsDeLaFicha(EMAIL_TEC)).not.toContain('Docker')

    const pdf = await generar(page, id, 'Curriculum - Nicolas Prado.pdf', info)
    esperarConocimientosDeLaFicha(pdf, despues)
    // Docker ya no está entre los conocimientos aunque el CV lo nombre en una tarea
    expect(enLateral(pdf, 'Docker')).toHaveLength(0)
    expect(entre(pdf, 'EXPERIENCIA LABORAL')).toContain('Despliegues con Docker y monitoreo de servicios.')
  })

  test('sin tecnologías en la ficha ni en el CV no hay sección de conocimientos', async ({ page }, info) => {
    const email = 'lorena.paz.e2e@example.com'
    const id = await subirCv(page, 'cv-lorena-paz.pdf', [
      'Lorena Paz', 'Recepcionista', `Email: ${email}`,
      'EXPERIENCIA LABORAL',
      'Recepcionista | Hotel Central',
      '2018 - Actualidad',
      '- Atencion de huespedes y reservas telefonicas.',
    ], email)
    expect(skillsDeLaFicha(email)).toEqual([])
    const pdf = await generar(page, id, 'Curriculum - Lorena Paz.pdf', info)
    esperarDisenoBase(pdf, 'Lorena Paz')
    expect(pdf.texto).not.toContain('CONOCIMIENTOS')
    expect(pdf.texto).toContain('HOTEL CENTRAL')
  })
})

test.describe('Currícula: más revisiones de las tecnologías de la ficha', () => {
  let admin: ClienteApi
  test.beforeAll(async () => {
    admin = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
  })

  /** Sube un CV mínimo con las líneas de experiencia dadas y devuelve el id. */
  const conCv = (page: Page, nombre: string, apellido: string, extra: string[]) => {
    const email = `${nombre}.${apellido}.e2e@example.com`.toLowerCase()
    const id = subirCv(page, `cv-${nombre}-${apellido}.pdf`.toLowerCase(), [`${nombre} ${apellido}`, `Email: ${email}`, ...extra], email)
    return id.then((valor) => ({ id: valor, email }))
  }

  test('los sinónimos del CV quedan en la ficha y en la currícula con el nombre del catálogo', async ({ page }, info) => {
    const { id, email } = await conCv(page, 'Ariel', 'Quiroga', [
      'Desarrollador Full Stack',
      'EXPERIENCIA LABORAL',
      'Desarrollador Full Stack | Web Patagonia',
      '2020 - Actualidad',
      '- APIs en NodeJS con base de datos Postgres.',
      '- Pantallas en ReactJS para el area comercial.',
      '- Infraestructura en Amazon Web Services.',
    ])
    const ficha = skillsDeLaFicha(email)
    expect(ficha).toEqual(expect.arrayContaining(['Node.js', 'PostgreSQL', 'React', 'AWS']))
    const pdf = await generar(page, id, 'Curriculum - Ariel Quiroga.pdf', info)
    esperarConocimientosDeLaFicha(pdf, ficha)
    // En conocimientos van los nombres del catálogo, no la forma en que lo escribió el CV
    for (const variante of ['NodeJS', 'Postgres', 'ReactJS', 'Amazon Web Services']) {
      expect(enLateral(pdf, variante), variante).toHaveLength(0)
    }
    expect(entre(pdf, 'EXPERIENCIA LABORAL')).toContain('APIs en NodeJS con base de datos Postgres.')
  })

  test('tecnologías de varias categorías: cada una bajo su propia categoría', async ({ page }, info) => {
    const { id, email } = await conCv(page, 'Bruno', 'Sala', [
      'EXPERIENCIA LABORAL', 'Desarrollador | Consultora Rio', '2021 - Actualidad', '- Desarrollo de sistemas internos.',
    ])
    // Dos tecnologías de cada una de cuatro categorías del catálogo
    const elegidas = sql(
      `select nombre from (select nombre, categoria, row_number() over (partition by categoria order by nombre) n ` +
        `from recruiting_skills where activo and categoria in ('Desarrollo','Bases de Datos','Cloud & DevOps','Data & Analytics')) t ` +
        `where n <= 2 order by categoria, nombre`,
    ).map((f) => f[0]!)
    expect(elegidas).toHaveLength(8)
    await admin.put(`/recruiting/candidatos/${id}`, { skills: elegidas })
    expect(skillsDeLaFicha(email)).toEqual(expect.arrayContaining(elegidas))
    const pdf = await generar(page, id, 'Curriculum - Bruno Sala.pdf', info)
    esperarConocimientosDeLaFicha(pdf, skillsDeLaFicha(email))
    for (const categoria of ['Desarrollo', 'Bases de Datos', 'Cloud & DevOps', 'Data & Analytics']) {
      expect(enLateral(pdf, categoria), `un solo rótulo «${categoria}»`).toHaveLength(1)
    }
  })

  test('muchas tecnologías en la ficha: siguen en la página siguiente sin perder ninguna', async ({ page }, info) => {
    const { id, email } = await conCv(page, 'Elena', 'Duarte', [
      'EXPERIENCIA LABORAL', 'Arquitecta de Software | Nodo Central', '2015 - Actualidad', '- Diseño de soluciones.',
    ])
    const muchas = sql('select nombre from recruiting_skills where activo and categoria is not null order by nombre limit 45').map((f) => f[0]!)
    await admin.put(`/recruiting/candidatos/${id}`, { skills: muchas })
    const pdf = await generar(page, id, 'Curriculum - Elena Duarte.pdf', info)
    esperarDisenoBase(pdf, 'Elena Duarte')
    expect(pdf.paginas).toBeGreaterThanOrEqual(2)
    esperarConocimientosDeLaFicha(pdf, skillsDeLaFicha(email))
    expect(new Set(pdf.renglones.filter((r) => r.x1 < ANCHO_LATERAL).map((r) => r.pagina)).size).toBeGreaterThanOrEqual(2)
  })

  test('una tecnología de la ficha que no está en el catálogo va a «Otras tecnologías», al final', async ({ page }, info) => {
    const { id, email } = await conCv(page, 'Gaston', 'Rey', [
      'EXPERIENCIA LABORAL', 'Desarrollador | Taller Digital', '2019 - Actualidad', '- Mantenimiento de sistemas.',
    ])
    await admin.put(`/recruiting/candidatos/${id}`, { skills: ['Python', 'Herramienta Propia XQ'] })
    expect(skillsDeLaFicha(email)).toEqual(expect.arrayContaining(['Python', 'Herramienta Propia XQ']))
    const pdf = await generar(page, id, 'Curriculum - Gaston Rey.pdf', info)
    const propia = enLateral(pdf, 'Herramienta Propia XQ')
    expect(propia).toHaveLength(1)
    expect(grupoDe(pdf, propia[0]!)).toBe(OTRAS)
    expect(grupoDe(pdf, enLateral(pdf, 'Python')[0]!)).toBe(categoriaDe('Python'))
    expect(posicion(pdf, OTRAS)).toBeGreaterThan(posicion(pdf, categoriaDe('Python')!))
  })

  test('una tecnología del listado del CV que no está en el catálogo se suma una vez, en «Otras tecnologías»', async ({ page }, info) => {
    const { id, email } = await conCv(page, 'Hernan', 'Vidal', [
      'EXPERIENCIA LABORAL', 'Analista Programador | Sistemas Delta', '2018 - Actualidad', '- Desarrollo de reportes.',
      'CONOCIMIENTOS TÉCNICOS',
      'Lenguajes: Python',
      'Herramientas: Zentrix Studio',
    ])
    const ficha = skillsDeLaFicha(email)
    expect(ficha).toContain('Python')
    expect(ficha).not.toContain('Zentrix Studio') // la ficha guarda solo tecnologías del catálogo
    const pdf = await generar(page, id, 'Curriculum - Hernan Vidal.pdf', info)
    esperarConocimientosDeLaFicha(pdf, ficha)
    const zentrix = enLateral(pdf, 'Zentrix Studio')
    expect(zentrix).toHaveLength(1)
    expect(grupoDe(pdf, zentrix[0]!)).toBe(OTRAS)
    // Los rótulos propios del CV no se convierten en grupos
    expect(enLateral(pdf, 'Lenguajes')).toHaveLength(0)
    expect(enLateral(pdf, 'Herramientas')).toHaveLength(0)
  })

  test('las habilidades de la ficha y las del CV aparecen una sola vez', async ({ page }, info) => {
    const { id } = await conCv(page, 'Irene', 'Molina', [
      'EXPERIENCIA LABORAL', 'Coordinadora | Clinica del Parque', '2017 - Actualidad', '- Coordinacion de turnos.',
      'HABILIDADES BLANDAS', 'Trabajo en equipo', 'Empatia',
    ])
    await admin.put(`/recruiting/candidatos/${id}`, { habilidades: ['Liderazgo', 'Trabajo en equipo'] })
    const pdf = await generar(page, id, 'Curriculum - Irene Molina.pdf', info)
    const titulo = renglon(pdf, 'HABILIDADES')
    expect(titulo.x1).toBeLessThan(ANCHO_LATERAL)
    for (const habilidad of ['Liderazgo', 'Trabajo en equipo', 'Empatia']) {
      const lineas = enLateral(pdf, habilidad)
      expect(lineas, habilidad).toHaveLength(1)
      expect(posicion(pdf, habilidad)).toBeGreaterThan(posicion(pdf, 'HABILIDADES'))
    }
  })

  test('si la ficha se queda sin tecnologías, la currícula no las toma de las tareas del CV', async ({ page }, info) => {
    const { id, email } = await conCv(page, 'Joaquin', 'Ponce', [
      'EXPERIENCIA LABORAL', 'Desarrollador | Soft Norte', '2020 - Actualidad', '- Servicios con Django y PostgreSQL.',
    ])
    expect(skillsDeLaFicha(email)).toEqual(expect.arrayContaining(['Django', 'PostgreSQL']))
    await admin.put(`/recruiting/candidatos/${id}`, { skills: [] })
    expect(skillsDeLaFicha(email)).toEqual([])
    const pdf = await generar(page, id, 'Curriculum - Joaquin Ponce.pdf', info)
    expect(pdf.texto).not.toContain('CONOCIMIENTOS')
    expect(entre(pdf, 'EXPERIENCIA LABORAL')).toContain('Servicios con Django y PostgreSQL.')
  })
})
