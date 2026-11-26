<script setup lang="ts">
import { Info } from '@lucide/vue'
import Tooltip from 'primevue/tooltip'

/** Ícono «cómo se calcula»: el criterio aparece al pasar el mouse o con el foco del teclado. */
defineProps<{ texto: string; titulo: string }>()

const vTooltip = Tooltip
</script>

<template>
  <button
    v-tooltip.top="{ value: texto, class: 'max-w-sm text-xs leading-relaxed' }"
    type="button"
    class="inline-flex h-6 w-6 shrink-0 cursor-help items-center justify-center rounded-full text-dark-400 transition-colors hover:bg-dark-100 hover:text-dark-600 focus-visible:outline-2 focus-visible:outline-primary-500"
    :aria-label="`Cómo se calcula: ${titulo}. ${texto}`"
  >
    <Info class="h-4 w-4" />
  </button>
</template>
