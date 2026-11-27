/**
 * Paleta de los dashboards de Recruiting y Manager (docs/Design-Tokens.md): cada tono tiene un significado fijo y se usa
 * igual en las tarjetas y en los gráficos, para que el color identifique siempre lo mismo.
 *
 * - marca (azul #0967D2): postulaciones y búsquedas abiertas
 * - celeste: entrevistas y usuarios externos
 * - violeta: ofertas y tiempo de cierre
 * - verde: ingresos y búsquedas cerradas (Ganadas)
 * - naranja: cancelaciones, pérdidas y alertas
 * - neutro: lo que no está disponible
 *
 * Las clases van escritas completas (no armadas) para que Tailwind las detecte al compilar.
 */

export type Tono = 'marca' | 'celeste' | 'violeta' | 'verde' | 'naranja' | 'neutro'

export interface ClasesTono {
  /** Fondo suave de la tarjeta (degradé muy claro sobre blanco). */
  fondo: string
  /** Borde de la tarjeta. */
  borde: string
  /** Franja de acento superior. */
  franja: string
  /** Pastilla del ícono. */
  icono: string
  /** Texto sobre fondo claro (contraste >= 4.5:1). */
  texto: string
  /** Etiqueta / badge. */
  badge: string
}

export const TONOS: Record<Tono, ClasesTono> = {
  marca: {
    fondo: 'bg-linear-to-br from-primary-50 via-white to-white',
    borde: 'border-primary-100',
    franja: 'bg-primary-500',
    icono: 'bg-primary-500 text-white',
    texto: 'text-primary-700',
    badge: 'bg-primary-50 text-primary-700 ring-primary-100',
  },
  celeste: {
    fondo: 'bg-linear-to-br from-accent-cyan-50 via-white to-white',
    borde: 'border-accent-cyan-100',
    franja: 'bg-accent-cyan',
    icono: 'bg-accent-cyan text-white',
    texto: 'text-accent-cyan-800',
    badge: 'bg-accent-cyan-50 text-accent-cyan-800 ring-accent-cyan-100',
  },
  violeta: {
    fondo: 'bg-linear-to-br from-accent-purple-50 via-white to-white',
    borde: 'border-accent-purple-100',
    franja: 'bg-accent-purple',
    icono: 'bg-accent-purple text-white',
    texto: 'text-accent-purple-700',
    badge: 'bg-accent-purple-50 text-accent-purple-700 ring-accent-purple-100',
  },
  verde: {
    fondo: 'bg-linear-to-br from-accent-green-50 via-white to-white',
    borde: 'border-accent-green-100',
    franja: 'bg-accent-green-700',
    icono: 'bg-accent-green-700 text-white',
    texto: 'text-accent-green-800',
    badge: 'bg-accent-green-50 text-accent-green-800 ring-accent-green-100',
  },
  naranja: {
    fondo: 'bg-linear-to-br from-accent-orange-50 via-white to-white',
    borde: 'border-accent-orange-100',
    franja: 'bg-accent-orange',
    icono: 'bg-accent-orange text-white',
    texto: 'text-accent-orange-800',
    badge: 'bg-accent-orange-50 text-accent-orange-800 ring-accent-orange-100',
  },
  neutro: {
    fondo: 'bg-white',
    borde: 'border-dark-200',
    franja: 'bg-dark-300',
    icono: 'bg-dark-100 text-dark-500',
    texto: 'text-dark-600',
    badge: 'bg-dark-100 text-dark-600 ring-dark-200',
  },
}

/** Colores de series de los gráficos (hex: van en estilos y SVG). Validados para daltonismo en el orden en que se usan. */
export const COLOR = {
  marca: '#0967d2',
  celeste: '#00acc1',
  violeta: '#8e24aa',
  verde: '#558b2f',
  naranja: '#fb8c00',
  /** Naranja 800: las canceladas, junto a las suspendidas (naranja base) en la misma barra. */
  naranjaOscuro: '#b84a00',
} as const
