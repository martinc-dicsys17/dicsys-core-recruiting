<script setup lang="ts">
import { Ban, Minus, type LucideIcon } from '@lucide/vue'
import { computed } from 'vue'

import { TONOS, type Tono } from '../paleta'
import AyudaMetrica from './AyudaMetrica.vue'

/**
 * Tarjeta de un indicador, con el tono de su métrica (paleta.ts). Distingue tres casos que no son lo mismo:
 * - un valor (que puede ser 0),
 * - «Sin datos»: no hay registros en el período para calcularlo,
 * - «No disponible»: el modelo de datos actual no permite calcularlo (con el motivo); va en gris.
 */
const props = defineProps<{
  titulo: string
  icono: LucideIcon
  tono: Tono
  /** Valor ya formateado; null = «Sin datos». */
  valor: string | null
  /** Unidad chica al lado del valor (por ejemplo «días»). */
  unidad?: string
  /** Línea de contexto bajo el valor (base del cálculo). */
  detalle?: string
  ayuda: string
  noDisponible?: boolean
  motivo?: string | null
  testId: string
}>()

const clases = computed(() => TONOS[props.noDisponible ? 'neutro' : props.tono])
</script>

<template>
  <article
    class="relative flex h-full flex-col overflow-hidden rounded-2xl border p-5 pt-6 shadow-soft"
    :class="[clases.fondo, clases.borde]"
    :data-testid="testId"
  >
    <span class="absolute inset-x-0 top-0 h-1" :class="clases.franja" aria-hidden="true"></span>
    <!-- ícono y ayuda arriba; el título en su propia línea, con todo el ancho de la tarjeta -->
    <div class="mb-3 flex items-start justify-between gap-3">
      <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl shadow-sm" :class="clases.icono">
        <component :is="icono" class="h-5 w-5" />
      </span>
      <AyudaMetrica :texto="ayuda" :titulo="titulo" />
    </div>
    <h3 class="mb-2 text-sm leading-snug font-semibold text-dark-700">{{ titulo }}</h3>

    <template v-if="noDisponible">
      <p class="flex items-center gap-2 text-xl font-bold text-dark-500" :data-testid="`${testId}-valor`">
        <Ban class="h-5 w-5" /> No disponible
      </p>
      <p v-if="motivo" class="mt-2 text-xs leading-relaxed text-dark-500" :data-testid="`${testId}-motivo`">{{ motivo }}</p>
    </template>
    <template v-else-if="valor === null">
      <p class="flex items-center gap-2 text-3xl font-bold text-dark-400" :data-testid="`${testId}-valor`">
        <Minus class="h-6 w-6" /> Sin datos
      </p>
      <p v-if="detalle" class="mt-2 text-sm text-dark-500">{{ detalle }}</p>
    </template>
    <template v-else>
      <p class="flex items-baseline gap-1.5">
        <span class="text-4xl leading-none font-extrabold tracking-tight tabular-nums" :class="clases.texto" :data-testid="`${testId}-valor`">{{ valor }}</span>
        <span v-if="unidad" class="text-base font-semibold text-dark-500">{{ unidad }}</span>
      </p>
      <p v-if="detalle" class="mt-2.5 text-sm leading-snug text-dark-600">{{ detalle }}</p>
    </template>
  </article>
</template>
