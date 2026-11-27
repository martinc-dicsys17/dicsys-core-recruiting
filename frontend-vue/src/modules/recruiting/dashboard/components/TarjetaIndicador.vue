<script setup lang="ts">
import { Ban, Minus, type LucideIcon } from '@lucide/vue'

import AyudaMetrica from './AyudaMetrica.vue'

/**
 * Tarjeta de un indicador. Distingue tres casos que no son lo mismo:
 * - un valor (que puede ser 0),
 * - «Sin datos»: no hay registros en el período para calcularlo,
 * - «No disponible»: el modelo de datos actual no permite calcularlo (con el motivo).
 */
defineProps<{
  titulo: string
  icono: LucideIcon
  /** Valor ya formateado; null = «Sin datos». */
  valor: string | null
  /** Línea de contexto bajo el valor (base del cálculo). */
  detalle?: string
  ayuda: string
  noDisponible?: boolean
  motivo?: string | null
  testId: string
}>()
</script>

<template>
  <article class="flex flex-col rounded-2xl border border-dark-100 bg-white p-5 shadow-soft" :data-testid="testId">
    <div class="mb-4 flex items-start justify-between gap-3">
      <div class="flex items-center gap-3">
        <span
          class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl shadow-soft"
          :class="noDisponible ? 'bg-dark-100 text-dark-500' : 'bg-linear-to-br from-primary-500 to-primary-700 text-white'"
        >
          <component :is="icono" class="h-5 w-5" />
        </span>
        <h3 class="text-sm font-semibold text-dark-700">{{ titulo }}</h3>
      </div>
      <AyudaMetrica :texto="ayuda" :titulo="titulo" />
    </div>

    <template v-if="noDisponible">
      <p class="flex items-center gap-2 text-lg font-bold text-dark-500" :data-testid="`${testId}-valor`">
        <Ban class="h-5 w-5" /> No disponible
      </p>
      <p v-if="motivo" class="mt-2 text-xs leading-relaxed text-dark-500">{{ motivo }}</p>
    </template>
    <template v-else-if="valor === null">
      <p class="flex items-center gap-2 text-2xl font-bold text-dark-400" :data-testid="`${testId}-valor`">
        <Minus class="h-5 w-5" /> Sin datos
      </p>
      <p v-if="detalle" class="mt-1 text-sm text-dark-500">{{ detalle }}</p>
    </template>
    <template v-else>
      <p class="text-3xl font-bold tracking-tight text-dark-900" :data-testid="`${testId}-valor`">{{ valor }}</p>
      <p v-if="detalle" class="mt-1 text-sm text-dark-500">{{ detalle }}</p>
    </template>
  </article>
</template>
