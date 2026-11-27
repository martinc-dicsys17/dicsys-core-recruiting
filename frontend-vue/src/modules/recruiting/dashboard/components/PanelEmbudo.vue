<script setup lang="ts">
import { Filter, ListTree } from '@lucide/vue'

import type { Embudo } from '../types'
import DistribucionActual from './DistribucionActual.vue'
import EmbudoConversion from './EmbudoConversion.vue'
import PanelSeccion from './PanelSeccion.vue'

/**
 * Embudo de conversión y, al lado, dónde están hoy esas mismas postulaciones. Son dos tarjetas (dos raíces) para que
 * cada dashboard las ubique en su grilla: `claseEmbudo` y `claseDistribucion` les dan el ancho.
 */
defineProps<{ embudo: Embudo; claseEmbudo?: string; claseDistribucion?: string }>()
</script>

<template>
  <PanelSeccion
    :class="claseEmbudo"
    titulo="Embudo de conversión"
    subtitulo="Postulaciones iniciadas en el período y las etapas que alcanzaron (aunque después las hayan descartado)"
    :icono="Filter"
    tono="marca"
    :ayuda="embudo.criterio"
    test-id="panel-embudo"
  >
    <EmbudoConversion :embudo="embudo" />
  </PanelSeccion>

  <PanelSeccion
    :class="claseDistribucion"
    titulo="Dónde están hoy"
    subtitulo="Etapa actual de esas postulaciones. No es lo que alcanzaron: una descartada figura en Descartados."
    :icono="ListTree"
    tono="neutro"
    test-id="panel-distribucion"
  >
    <DistribucionActual :distribucion="embudo.distribucion_actual" />
  </PanelSeccion>
</template>
