<script setup lang="ts">
import { AlertTriangle, UsersRound } from '@lucide/vue'
import { computed } from 'vue'

import { useAnalisisExternos } from '../composables/useMetricasDashboard'
import { formatoNumero, formatoPorcentaje } from '../filtros'
import type { PeriodoMetricas } from '../types'

/**
 * Usuarios externos: lo que se conserva del Manager Dashboard del rol Administrador (resumen, alertas de gestión y
 * comparativa por usuario), con la misma API y el mismo cálculo. Usa el período de los filtros como rango de fechas;
 * área y seniority no aplican (el análisis es por persona, no por búsqueda).
 */
const props = defineProps<{ periodo: PeriodoMetricas }>()

const TARJETA = 'rounded-2xl border border-dark-100 bg-white p-6 shadow-soft'
const rango = computed(() => ({ desde: props.periodo.desde, hasta: props.periodo.hasta }))
const analisis = useAnalisisExternos(rango)
const datos = computed(() => analisis.data.value)
const alertas = computed(() => (datos.value?.alertas ?? []).slice(0, 6))
const COLOR_SEVERIDAD = {
  alta: 'border-red-200 bg-red-50 text-red-800',
  media: 'border-amber-200 bg-amber-50 text-amber-800',
  baja: 'border-dark-100 bg-dark-50 text-dark-700',
} as const
</script>

<template>
  <section :class="TARJETA" aria-labelledby="titulo-externos" data-testid="panel-externos">
    <header class="mb-4">
      <h2 id="titulo-externos" class="flex items-center gap-2 text-lg font-semibold text-dark-900">
        <UsersRound class="h-5 w-5 text-primary-600" /> Usuarios externos
      </h2>
      <p class="text-sm text-dark-500">
        Candidatos presentados por Freelance y Consultoras en
        {{ periodo.desde ? 'el período' : 'todo el historial (el análisis usa rangos de fechas)' }}. Área y seniority no
        aplican: el análisis es por persona.
      </p>
    </header>

    <p v-if="analisis.isError.value" class="rounded-xl bg-dark-50 px-4 py-6 text-center text-sm text-dark-500">
      {{ analisis.error.value?.message }}
    </p>
    <div v-else-if="!datos" class="h-32 animate-pulse rounded-xl bg-dark-50" aria-busy="true"></div>
    <p
      v-else-if="!datos.externos.length"
      class="rounded-xl bg-dark-50 px-4 py-6 text-center text-sm text-dark-500"
      data-testid="externos-vacio"
    >
      Sin datos: no hay usuarios externos con actividad en el período.
    </p>
    <template v-else>
      <dl class="mb-5 grid grid-cols-[repeat(auto-fit,minmax(10rem,1fr))] gap-3 text-center">
        <div class="rounded-xl bg-dark-50 p-3">
          <dt class="text-xs text-dark-500">Candidatos presentados</dt>
          <dd class="text-xl font-bold text-dark-900">{{ formatoNumero(datos.resumen.postulaciones) }}</dd>
        </div>
        <div class="rounded-xl bg-dark-50 p-3">
          <dt class="text-xs text-dark-500">Tasa de avance</dt>
          <dd class="text-xl font-bold text-dark-900">{{ formatoPorcentaje(datos.resumen.tasa_avance) }}</dd>
        </div>
        <div class="rounded-xl bg-dark-50 p-3">
          <dt class="text-xs text-dark-500">Llegaron a entrevista</dt>
          <dd class="text-xl font-bold text-dark-900">{{ formatoNumero(datos.resumen.entrevista) }}</dd>
        </div>
        <div class="rounded-xl bg-dark-50 p-3">
          <dt class="text-xs text-dark-500">Contratados</dt>
          <dd class="text-xl font-bold text-dark-900">{{ formatoNumero(datos.resumen.contratados) }}</dd>
        </div>
      </dl>

      <div v-if="alertas.length" class="mb-5" data-testid="externos-alertas">
        <h3 class="mb-2 text-sm font-semibold text-dark-800">Alertas de gestión</h3>
        <ul class="space-y-2">
          <li
            v-for="(a, i) in alertas"
            :key="`${a.usuario_id}-${a.tipo}-${i}`"
            class="flex gap-2 rounded-xl border px-3 py-2 text-sm"
            :class="COLOR_SEVERIDAD[a.severidad]"
          >
            <AlertTriangle class="mt-0.5 h-4 w-4 shrink-0" />
            <span><strong class="font-semibold">{{ a.externo }}:</strong> {{ a.mensaje }}</span>
          </li>
        </ul>
      </div>

      <h3 class="mb-2 text-sm font-semibold text-dark-800">Comparativa por usuario externo</h3>
      <table class="w-full text-left text-sm" data-testid="externos-comparativa">
        <thead class="border-b border-dark-200 text-xs text-dark-500">
          <tr>
            <th class="py-2 font-semibold">Usuario</th>
            <th class="py-2 font-semibold">Tipo</th>
            <th class="py-2 text-right font-semibold">Búsquedas asignadas</th>
            <th class="py-2 text-right font-semibold">Presentados</th>
            <th class="py-2 text-right font-semibold">Tasa de avance</th>
            <th class="py-2 text-right font-semibold">Entrevista</th>
            <th class="py-2 text-right font-semibold">Contratados</th>
            <th class="py-2 text-right font-semibold">Descartados</th>
          </tr>
        </thead>
        <tbody class="tabular-nums">
          <tr v-for="e in datos.externos" :key="e.usuario_id" class="border-b border-dark-100">
            <td class="py-2 font-medium text-dark-800">{{ e.nombre }}</td>
            <td class="py-2 text-dark-600">{{ e.tipo }}</td>
            <td class="py-2 text-right">{{ formatoNumero(e.busquedas_asignadas) }}</td>
            <td class="py-2 text-right">{{ formatoNumero(e.postulaciones) }}</td>
            <td class="py-2 text-right">{{ formatoPorcentaje(e.tasa_avance) }}</td>
            <td class="py-2 text-right">{{ formatoNumero(e.entrevista) }}</td>
            <td class="py-2 text-right">{{ formatoNumero(e.contratados) }}</td>
            <td class="py-2 text-right">{{ formatoNumero(e.descartados) }}</td>
          </tr>
        </tbody>
      </table>
    </template>
  </section>
</template>
