<script setup lang="ts">
import { computed } from 'vue'

import { formatoNumero } from '../filtros'
import { anchoBarra } from '../presentacion'

/**
 * Dónde están hoy las postulaciones del período (su etapa actual). Va en gris, aparte del embudo: no es lo que
 * alcanzaron, y una postulación descartada figura en Descartados aunque haya llegado lejos.
 */
const props = defineProps<{ distribucion: { etapa: string; cantidad: number }[] }>()

const maximo = computed(() => Math.max(0, ...props.distribucion.map((d) => d.cantidad)))
</script>

<template>
  <div data-testid="distribucion-actual">
    <p v-if="!distribucion.length" class="text-sm text-dark-500">Sin datos: no hay postulaciones en el período.</p>
    <table v-else class="w-full text-sm">
      <caption class="sr-only">Etapa actual de las postulaciones del período</caption>
      <tbody>
        <tr v-for="fila in distribucion" :key="fila.etapa" :class="fila.cantidad ? '' : 'text-dark-400'">
          <th scope="row" class="w-44 py-1 pr-3 text-left text-xs font-medium" :class="fila.cantidad ? 'text-dark-700' : ''">
            {{ fila.etapa }}
          </th>
          <td class="py-1">
            <div class="flex items-center gap-2">
              <div
                class="h-3 rounded-r bg-primary-200"
                :style="{ width: `${anchoBarra(fila.cantidad, maximo) * 0.75}%` }"
                aria-hidden="true"
              ></div>
              <span class="text-xs tabular-nums" :class="fila.cantidad ? 'font-semibold text-dark-800' : ''">
                {{ formatoNumero(fila.cantidad) }}
              </span>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
