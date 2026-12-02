import { ADMIN, ClienteApi } from '../api'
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
import { estadoDe, expect, test } from '../fixtures'
import { candidatoEnBase } from '../helpers'
import { type PdfAnalizado, renglon } from '../pdf'
import { sql } from '../stack'

/**
 * Generar Currícula con candidatos ficticios de perfiles y formatos distintos: cada CV se sube por la carga individual,
 * el reclutador completa o corrige la ficha y la currícula tiene que salir con el formato de la referencia y con los
 * datos de ese candidato en su lugar (contacto de la ficha, experiencia y formación del CV, nada sensible).
 */
test.use({ storageState: estadoDe('autorizado') })
test.describe.configure({ mode: 'serial' })

let admin: ClienteApi
test.beforeAll(async () => {
  admin = await ClienteApi.ingresar(ADMIN.email, ADMIN.password)
})

/** Ningún texto cruza de una columna a la otra ni se sale de la hoja (fuera del encabezado y del pie). */
function esperarSinDesbordes(pdf: PdfAnalizado) {
  const cuerpo = pdf.renglones.filter((r) => r.y0 > ALTO_ENCABEZADO && r.y1 < pdf.alto - 40)
  for (const r of cuerpo) {
    const lateral = r.x1 <= ANCHO_LATERAL
    const principal = r.x0 >= X_PRINCIPAL && r.x1 <= X_DERECHA + 2
    expect(lateral || principal, `«${r.texto}» (x ${Math.round(r.x0)}-${Math.round(r.x1)}, página ${r.pagina})`).toBe(true)
  }
}

/** La columna lateral contiene el texto (aunque lo haya partido en varios renglones). */
function esperarEnLateral(pdf: PdfAnalizado, texto: string) {
  const lateral = pdf.renglones.filter((r) => r.x1 <= ANCHO_LATERAL).map((r) => r.texto).join('')
  expect(lateral.replace(/\s+/g, ''), texto).toContain(texto.replace(/\s+/g, ''))
}

interface Experiencia {
  empresa: string
  puesto: string
  periodo: string
  tarea: string
}

interface Perfil {
  caso: string
  nombre: string
  email: string
  archivo: string
  lineas: string[]
  experiencias: Experiencia[]
  formacion: string[]
  lateral: string[]
}

const PERFILES: Perfil[] = [
  {
    caso: 'QA con títulos de sección en mayúsculas',
    nombre: 'Mariana Quiroga',
    email: 'mariana.quiroga.e2e@example.com',
    archivo: 'cv-mariana-quiroga.pdf',
    lineas: [
      'Mariana Quiroga', 'Analista QA', 'Email: mariana.quiroga.e2e@example.com', 'Telefono: +5493515558101',
      'EXPERIENCIA LABORAL',
      'QA Analyst | Banco Andino S.A.', '06/2021 - Actualidad',
      '- Diseño y ejecución de casos de prueba de la banca móvil.',
      'Tester Manual | Software Pampa', '03/2018 - 05/2021',
      '- Pruebas de regresión y registro de defectos.',
      'FORMACIÓN ACADÉMICA', 'Universidad Tecnologica Nacional', 'Tecnicatura en Programacion', '2015 - 2017',
      'IDIOMAS', 'Inglés (B1)',
    ],
    experiencias: [
      { empresa: 'BANCO ANDINO S.A.', puesto: 'QA Analyst', periodo: '06/2021 - Actualidad', tarea: 'Diseño y ejecución de casos' },
      { empresa: 'SOFTWARE PAMPA', puesto: 'Tester Manual', periodo: '03/2018 - 05/2021', tarea: 'Pruebas de regresión' },
    ],
    formacion: ['Universidad Tecnologica Nacional', 'Tecnicatura en Programacion', '2015 - 2017'],
    lateral: ['Inglés (B1)'],
  },
  {
    caso: 'DevOps con el CV en inglés',
    nombre: 'Pablo Ledesma',
    email: 'pablo.ledesma.e2e@example.com',
    archivo: 'cv-pablo-ledesma.pdf',
    lineas: [
      'Pablo Ledesma', 'DevOps Engineer', 'Email: pablo.ledesma.e2e@example.com', 'Phone: +5493515558201',
      'EXPERIENCE',
      'Site Reliability Engineer at CloudSur', 'June 2020 - Present',
      '- Kubernetes clusters and continuous integration pipelines.',
      'Systems Administrator at Datacenter Norte', 'May 2016 - May 2020',
      '- Linux servers, backups and monitoring.',
      'EDUCATION', 'Universidad Nacional de La Plata', 'Computer Engineering', '2010 - 2016',
      'LANGUAGES', 'Spanish (Native)', 'English (C2)',
    ],
    experiencias: [
      { empresa: 'CLOUDSUR', puesto: 'Site Reliability Engineer', periodo: 'June 2020 - Present', tarea: 'Kubernetes clusters' },
      { empresa: 'DATACENTER NORTE', puesto: 'Systems Administrator', periodo: 'May 2016 - May 2020', tarea: 'Linux servers' },
    ],
    formacion: ['Universidad Nacional de La Plata', 'Computer Engineering', '2010 - 2016'],
    lateral: ['Spanish (Native)', 'English (C2)'],
  },
  {
    caso: 'diseñadora con el CV en Word, con tildes y eñes',
    nombre: 'Lucia Ferrer',
    email: 'lucia.ferrer.e2e@example.com',
    archivo: 'cv-lucia-ferrer.docx',
    lineas: [
      'Lucia Ferrer', 'Diseñadora UX/UI', 'Email: lucia.ferrer.e2e@example.com', 'Teléfono: +5493515558301',
      'EXPERIENCIA LABORAL',
      'Diseñadora UX | Estudio Círculo', 'Abril 2021 - Actualidad',
      '- Investigación con usuarios y prototipos navegables.',
      'Diseñadora Gráfica | Imprenta Ñandú', '2017 - 2021',
      '- Piezas gráficas para campañas de vía pública.',
      'FORMACIÓN', 'Universidad de Buenos Aires', 'Diseño Gráfico', '2011 - 2016',
      'IDIOMAS', 'Inglés - Avanzado',
    ],
    experiencias: [
      { empresa: 'ESTUDIO CÍRCULO', puesto: 'Diseñadora UX', periodo: 'Abril 2021 - Actualidad', tarea: 'Investigación con usuarios' },
      { empresa: 'IMPRENTA ÑANDÚ', puesto: 'Diseñadora Gráfica', periodo: '2017 - 2021', tarea: 'Piezas gráficas' },
    ],
    formacion: ['Universidad de Buenos Aires', 'Diseño Gráfico', '2011 - 2016'],
    lateral: ['Inglés - Avanzado'],
  },
  {
    caso: 'líder de proyectos con títulos de sección en minúsculas',
    nombre: 'Roberto Aguirre',
    email: 'roberto.aguirre.e2e@example.com',
    archivo: 'cv-roberto-aguirre.pdf',
    lineas: [
      'Roberto Aguirre', 'Project Manager', 'Email: roberto.aguirre.e2e@example.com', 'Telefono: +5493515558401',
      'Experiencia Laboral',
      'Gerente de Proyectos | Telecom Austral S.A.', '2019 - Actualidad',
      '- Gestión de proyectos de infraestructura de red.',
      'Líder de Proyecto | Redes del Centro', '2014 - 2019',
      '- Planificación y seguimiento de obras.',
      'Formación Académica', 'Universidad Nacional de Cordoba', 'Ingeniería en Telecomunicaciones', '2006 - 2013',
      'Certificaciones', 'PMP - Project Management Professional',
      'Idiomas', 'Inglés (C1)',
    ],
    experiencias: [
      { empresa: 'TELECOM AUSTRAL S.A.', puesto: 'Gerente de Proyectos', periodo: '2019 - Actualidad', tarea: 'Gestión de proyectos' },
      { empresa: 'REDES DEL CENTRO', puesto: 'Líder de Proyecto', periodo: '2014 - 2019', tarea: 'Planificación y seguimiento' },
    ],
    formacion: ['Universidad Nacional de Cordoba', 'Ingeniería en Telecomunicaciones', '2006 - 2013'],
    lateral: ['PMP - Project Management Professional', 'Inglés (C1)'],
  },
]

test.describe('Currícula con CV ficticios de distintos perfiles', () => {
  for (const p of PERFILES) {
    test(`${p.caso}: formato de la referencia con los datos del candidato`, async ({ page }, info) => {
      const id = await subirCv(page, p.archivo, p.lineas, p.email)
      const pdf = await generar(page, id, `Curriculum - ${p.nombre}.pdf`, info)
      esperarDisenoBase(pdf, p.nombre)
      esperarSinDesbordes(pdf)

      // Perfil: el puesto de la ficha (o, si la carga no lo detectó, el título del CV) encabeza
      esperarPuestoPrincipal(pdf, puestoDeLaFicha(p.email) || p.lineas[1]!)
      // Contacto: el de la ficha, en la columna lateral
      const [email, telefono] = candidatoEnBase(p.email, 'email, telefono')!
      esperarEnLateral(pdf, email!)
      if (telefono) esperarEnLateral(pdf, telefono)

      // Experiencia: cada una con su empresa, puesto, período a la derecha y tarea, la más reciente primero
      for (const [k, e] of p.experiencias.entries()) {
        const empresa = renglon(pdf, e.empresa)
        expect(empresa.x0, e.empresa).toBeGreaterThan(X_PRINCIPAL)
        const periodo = renglon(pdf, e.periodo)
        expect(periodo.x1, e.periodo).toBeGreaterThan(X_DERECHA - 4)
        expect(Math.abs(periodo.y0 - empresa.y0), e.periodo).toBeLessThan(4)
        expect(posicion(pdf, e.tarea), e.tarea).toBeGreaterThan(posicion(pdf, e.empresa))
        expect(entre(pdf, e.empresa, p.experiencias[k + 1]?.empresa ?? 'FORMACIÓN PROFESIONAL')).toContain(e.puesto)
        const siguiente = p.experiencias[k + 1]
        if (siguiente) expect(posicion(pdf, e.empresa)).toBeLessThan(posicion(pdf, siguiente.empresa))
      }
      // Formación en la columna principal, después de la experiencia
      for (const dato of p.formacion) {
        expect(renglon(pdf, dato).x0, dato).toBeGreaterThan(X_PRINCIPAL)
        expect(posicion(pdf, dato), dato).toBeGreaterThan(posicion(pdf, 'FORMACIÓN PROFESIONAL'))
      }
      expect(posicion(pdf, 'EXPERIENCIA LABORAL')).toBeLessThan(posicion(pdf, 'FORMACIÓN PROFESIONAL'))
      // Idiomas y formación complementaria en la columna lateral
      for (const dato of p.lateral) esperarEnLateral(pdf, dato)
      // Los títulos de sección del CV no quedan como texto suelto
      expect(pdf.texto).not.toMatch(/\b(EXPERIENCE|EDUCATION|LANGUAGES|Experiencia Laboral|Formación Académica)\b/)
    })
  }

  test('cada currícula tiene solo los datos de su candidato', async ({ page }, info) => {
    for (const p of PERFILES) {
      const id = candidatoEnBase(p.email, 'id')![0]!
      const pdf = await generar(page, id, `Curriculum - ${p.nombre}.pdf`, info)
      for (const otro of PERFILES.filter((o) => o !== p)) {
        expect(pdf.texto, `${otro.nombre} en la currícula de ${p.nombre}`).not.toContain(otro.nombre)
        expect(pdf.texto, `${otro.email} en la currícula de ${p.nombre}`).not.toContain(otro.email)
        for (const e of otro.experiencias) expect(pdf.texto, e.empresa).not.toContain(e.empresa)
      }
    }
  })
})

test.describe('Currícula con los datos que carga el reclutador en la ficha', () => {
  test('la ficha completa el contacto, manda sobre el CV y no muestra datos sensibles', async ({ page }, info) => {
    const email = 'federico.lagos.e2e@example.com'
    const id = await subirCv(page, 'cv-federico-lagos.pdf', [
      'Federico Lagos', 'Tester', `Email: ${email}`, 'Telefono: +5493515558501',
      'EXPERIENCIA LABORAL', 'Tester | Calidad Total S.R.L.', '2020 - Actualidad', '- Pruebas funcionales.',
    ], email)
    const [ciudadId, ciudad, provinciaId, provincia] = sql(
      'select c.ciudad_id, c.nombre, p.provincia_id, p.nombre from recruiting_ciudades c ' +
        'join recruiting_provincias p on p.provincia_id = c.provincia_id order by (c.nombre = \'Rio Cuarto\') desc, c.nombre limit 1',
    )[0]!
    await admin.put(`/recruiting/candidatos/${id}`, {
      telefono: '+5493515558599',
      linkedin_url: 'https://www.linkedin.com/in/federico-lagos-e2e',
      provincia_id: Number(provinciaId),
      ciudad_id: Number(ciudadId),
      headline: 'Analista QA',
      seniority: 'Semi Senior',
      dni: '28999111',
      fecha_nacimiento: '1985-06-20',
      pretension_salarial: 1800000,
    })
    const telefono = candidatoEnBase(email, 'telefono')![0]!
    const pdf = await generar(page, id, 'Curriculum - Federico Lagos.pdf', info)
    esperarDisenoBase(pdf, 'Federico Lagos')
    esperarSinDesbordes(pdf)

    // Contacto de la ficha en la columna lateral: email, teléfono nuevo, ubicación y LinkedIn sin «https://www.»
    esperarEnLateral(pdf, email)
    esperarEnLateral(pdf, telefono)
    esperarEnLateral(pdf, `${ciudad}, ${provincia}`)
    esperarEnLateral(pdf, 'linkedin.com/in/federico-lagos-e2e')
    expect(pdf.texto).not.toContain('https://')
    expect(pdf.texto).not.toContain('5493515558501') // el teléfono viejo del CV
    // Perfil: puesto y seniority de la ficha; «Tester» (título del CV) es un sinónimo de QA y no se repite
    esperarPuestoPrincipal(pdf, 'Analista QA')
    expect(entre(pdf, 'PERFIL TÉCNICO', 'EXPERIENCIA LABORAL')).toBe('Analista QA Seniority: Semi Senior')
    // Nada sensible de la ficha
    for (const sensible of ['28999111', '28.999.111', '1985', '20/06', '1800000', '1.800.000', 'DNI', 'Pretensión']) {
      expect(pdf.texto, sensible).not.toContain(sensible)
    }
  })

  test('si el reclutador corrige el nombre en la ficha, la currícula sale con el nombre corregido', async ({ page }, info) => {
    const email = 'gabriela.torrez.e2e@example.com'
    const id = await subirCv(page, 'cv-gabriela-torrez.pdf', [
      'Gabriela Torrez', 'Analista Funcional', `Email: ${email}`,
      'EXPERIENCIA LABORAL', 'Analista Funcional | Seguros del Litoral', '2019 - Actualidad', '- Relevamiento de procesos.',
    ], email)
    await admin.put(`/recruiting/candidatos/${id}`, { apellido: 'Torres' })
    const pdf = await generar(page, id, 'Curriculum - Gabriela Torres.pdf', info)
    esperarDisenoBase(pdf, 'Gabriela Torres')
    // El renglón del nombre del CV («Gabriela Torrez») no queda como título; el email no cambió y sigue igual
    const sinEmail = pdf.texto.replace(email, '')
    expect(sinEmail.toUpperCase()).not.toContain('TORREZ')
    esperarEnLateral(pdf, email)
    expect(pdf.texto).toContain('SEGUROS DEL LITORAL')
  })

  test('textos largos: se acomodan dentro de su columna sin perder nada', async ({ page }, info) => {
    const email = 'maximiliano.fernandez.rodriguez.e2e@example.com'
    const tarea =
      'Coordinacion integral de la migracion de los sistemas de facturacion, cobranzas y atencion al cliente hacia ' +
      'la nueva plataforma corporativa, con capacitacion de los equipos de las sucursales del interior del pais.'
    // El PDF de prueba no corta renglones: la tarea va partida como en un CV real (la currícula la vuelve a unir)
    const id = await subirCv(page, 'cv-maximiliano-fernandez.pdf', [
      'Maximiliano Fernandez Rodriguez', 'Analista de Sistemas', `Email: ${email}`,
      'EXPERIENCIA LABORAL',
      'Analista de Sistemas | Compania Argentina de Servicios Informaticos y Telecom S.A.',
      '2016 - Actualidad',
      '- Coordinacion integral de la migracion de los sistemas de facturacion, cobranzas y atencion',
      'al cliente hacia la nueva plataforma corporativa, con capacitacion de los equipos de las',
      'sucursales del interior del pais.',
      'IDIOMAS', 'Ingles (B2) - Lectura y escritura tecnica avanzada, conversacion intermedia',
    ], email)
    const pdf = await generar(page, id, 'Curriculum - Maximiliano Fernandez Rodriguez.pdf', info)
    esperarDisenoBase(pdf, 'Maximiliano Fernandez Rodriguez')
    esperarSinDesbordes(pdf)
    esperarEnLateral(pdf, email)
    esperarEnLateral(pdf, 'Ingles (B2) - Lectura y escritura tecnica avanzada, conversacion intermedia')
    expect(pdf.texto).toContain(tarea)
    // La razón social completa (una de más de 45 letras no va en mayúsculas, para no armar un bloque gritado)
    const empresa = 'Compania Argentina de Servicios Informaticos y Telecom S.A.'
    expect(pdf.texto).toContain(empresa)
    // el período sigue a la derecha, a la altura del primer renglón de la empresa, aunque ocupe dos
    const periodo = renglon(pdf, '2016 - Actualidad')
    expect(periodo.x1).toBeGreaterThan(X_DERECHA - 4)
    expect(Math.abs(periodo.y0 - renglon(pdf, 'Compania Argentina').y0)).toBeLessThan(4)
    expect(posicion(pdf, 'Compania Argentina')).toBeLessThan(posicion(pdf, 'Coordinacion integral'))
    expect(enLateral(pdf, 'IDIOMAS')).toHaveLength(1)
  })
})
