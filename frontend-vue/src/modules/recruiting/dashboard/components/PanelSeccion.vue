<script setup lang="ts">
import type { LucideIcon } from '@lucide/vue'
import { computed, useId } from 'vue'

import { TONOS, type Tono } from '../paleta'
import AyudaMetrica from './AyudaMetrica.vue'

/**
 * Tarjeta de una sección del dashboard: encabezado con el ícono en el tono de la métrica, título, subtítulo y el
 * «cómo se calcula». El contenido va en el slot; `extra` queda a la derecha del título (por ejemplo, una etiqueta).
 */
const props = defineProps<{
  titulo: string
  subtitulo?: string
  icono?: LucideIcon
  tono?: Tono
  ayuda?: string
  testId: string
}>()

const id = useId()
const clases = computed(() => TONOS[props.tono ?? 'marca'])
</script>

<template>
  <section
    class="flex h-full flex-col rounded-2xl border border-dark-200/70 bg-white p-6 shadow-soft"
    :aria-labelledby="id"
    :data-testid="testId"
  >
    <header class="mb-5 flex items-start justify-between gap-4">
      <div class="flex min-w-0 items-start gap-3">
        <span v-if="icono" class="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ring-1" :class="clases.badge">
          <component :is="icono" class="h-[18px] w-[18px]" />
        </span>
        <div class="min-w-0">
          <h2 :id="id" class="text-lg leading-tight font-bold text-dark-900">{{ titulo }}</h2>
          <p v-if="subtitulo" class="mt-1 text-sm text-dark-500">{{ subtitulo }}</p>
        </div>
      </div>
      <div class="flex shrink-0 items-center gap-2">
        <slot name="extra" />
        <AyudaMetrica v-if="ayuda" :texto="ayuda" :titulo="titulo" />
      </div>
    </header>
    <div class="min-w-0 flex-1">
      <slot />
    </div>
  </section>
</template>
