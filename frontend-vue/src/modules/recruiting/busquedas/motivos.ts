/**
 * Motivos de un cambio de estado de una búsqueda (suspender, cancelar o cerrar anticipadamente). Los valores son las
 * claves que acepta el backend (y la base); las etiquetas son lo que ve el usuario.
 */
export const CATEGORIAS_MOTIVO = [
  { valor: 'decision_cliente', etiqueta: 'Decisión del cliente o área solicitante' },
  { valor: 'cambio_prioridades', etiqueta: 'Cambio de prioridades del negocio' },
  { valor: 'presupuesto', etiqueta: 'Presupuesto' },
  { valor: 'cubierta_otro_medio', etiqueta: 'Posición cubierta por otro medio' },
  { valor: 'decision_recruiting', etiqueta: 'Decisión de Recruiting' },
  { valor: 'otros', etiqueta: 'Otros' },
] as const

export type CategoriaMotivo = (typeof CATEGORIAS_MOTIVO)[number]['valor']

/** El motivo que pide el modal: la categoría es obligatoria; la descripción, opcional. */
export interface MotivoEstado {
  motivo_categoria: CategoriaMotivo
  motivo_descripcion: string | null
}

export const etiquetaCategoria = (valor: string | null | undefined): string =>
  CATEGORIAS_MOTIVO.find((c) => c.valor === valor)?.etiqueta ?? ''

/** Estados a los que no se llega sin decir por qué. */
export const ESTADOS_CON_MOTIVO = ['Suspendida', 'Cancelada'] as const
export const pideMotivo = (estado: string): boolean => (ESTADOS_CON_MOTIVO as readonly string[]).includes(estado)
