import type { AvisoLider } from './types'

/**
 * Aviso por mail al líder cuando un candidato pasa a «Entrevista Líder Dicsys». La decisión de a quién se le avisa la toma
 * el backend (`GET .../aviso-lider`, la misma búsqueda por nombre que usa al enviar); acá solo se elige qué texto mostrar.
 */
export const ETAPA_ENTREVISTA_LIDER = 'Entrevista Líder Dicsys'

export const TEXTO_AVISO_ENVIO = 'Se le enviará un email al líder avisándole que el candidato pasa a su entrevista.'
export const TEXTO_SIN_LIDER = 'Esta búsqueda no tiene líder asignado. No se enviará email.'
export const TEXTO_LIDER_AMBIGUO = 'Hay más de un líder con ese nombre. No se enviará email.'
export const TEXTO_CONSULTANDO = 'Consultando al líder de la búsqueda...'
export const TEXTO_ERROR_CONSULTA = 'No se pudo consultar al líder de la búsqueda. El aviso, si corresponde, se envía igual al confirmar.'
export const textoNoEnCatalogo = (nombre: string): string => `${nombre} no está en el catálogo de líderes. No se enviará email.`
export const textoSinEmail = (nombre: string): string => `${nombre} no tiene email cargado. No se enviará email.`

export type BloqueAvisoLider =
  | { tipo: 'consultando'; mensaje: string }
  | { tipo: 'envio'; lider: string; email: string; mensaje: string }
  | { tipo: 'advertencia'; mensaje: string }

/** Qué mostrar bajo el combo de etapas: nada si la etapa elegida no es Entrevista Líder Dicsys (el combo da nombres canónicos). */
export function bloqueAvisoLider(
  etapaElegida: string | null | undefined,
  aviso: AvisoLider | null | undefined,
  consulta: { cargando: boolean; error: boolean },
): BloqueAvisoLider | null {
  if (etapaElegida !== ETAPA_ENTREVISTA_LIDER) return null
  if (consulta.error) return { tipo: 'advertencia', mensaje: TEXTO_ERROR_CONSULTA }
  if (consulta.cargando || !aviso) return { tipo: 'consultando', mensaje: TEXTO_CONSULTANDO }
  switch (aviso.estado) {
    case 'con_email':
      return { tipo: 'envio', lider: aviso.lider_nombre ?? '', email: aviso.lider_email ?? '', mensaje: TEXTO_AVISO_ENVIO }
    case 'sin_email':
      return { tipo: 'advertencia', mensaje: textoSinEmail(aviso.lider_nombre ?? 'El líder') }
    case 'no_en_catalogo':
      return { tipo: 'advertencia', mensaje: textoNoEnCatalogo(aviso.lider_nombre ?? 'El líder') }
    case 'ambiguo':
      return { tipo: 'advertencia', mensaje: TEXTO_LIDER_AMBIGUO }
    default:
      return { tipo: 'advertencia', mensaje: TEXTO_SIN_LIDER }
  }
}
