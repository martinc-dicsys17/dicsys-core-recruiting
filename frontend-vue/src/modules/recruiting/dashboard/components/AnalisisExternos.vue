<script setup lang="ts">
import { AlertTriangle, UsersRound } from '@lucide/vue'
import { computed } from 'vue'

import { useAnalisisExternos } from '../composables/useMetricasDashboard'
import { formatoNumero, formatoPorcentaje } from '../filtros'
import { COLOR, TONOS, type Tono } from '../paleta'
import type { PeriodoMetricas, ResumenExternos } from '../types'
import PanelSeccion from './PanelSeccion.vue'

/**
 * Usuarios externos: lo que se conserva del Manager Dashboard del rol Administrador (resumen, alertas de gestión y
 * comparativa por usuario), con la misma API y el mismo cálculo. Usa el período de los filtros como rango de fechas;
 * área y seniority no aplican (el análisis es por persona, no por búsqueda).
 */
const props = defineProps<{ periodo: PeriodoMetricas }>()

const rango = computed(() => ({ desde: props.periodo.desde, hasta: props.periodo.hasta }))
const analisis = useAnalisisExternos(rango)
const datos = computed(() => analisis.data.value)
const alertas = computed(() => (datos.value?.alertas ?? []).slice(0, 6))

/** Resumen: cada número con el tono de la etapa que representa (paleta.ts). */
const RESUMEN: { clave: keyof ResumenExternos; nombre: string; tono: Tono; acento: string; porcentaje?: boolean }[] = [
  { clave: 'postulaciones', nombre: 'Candidatos presentados', tono: 'marca', acento: 'border-l-primary-500' },
  { clave: 'tasa_avance', nombre: 'Tasa de avance', tono: 'celeste', acento: 'border-l-accent-cyan', porcentaje: true },
  { clave: 'entrevista', nombre: 'Llegaron a entrevista', tono: 'violeta', acento: 'border-l-accent-purple' },
  { clave: 'contratados', nombre: 'Contratados', tono: 'verde', acento: 'border-l-accent-green-700' },
]
const valor = (r: ResumenExternos, clave: keyof ResumenExternos, porcentaje?: boolean) =>
  porcentaje ? formatoPorcentaje(r[clave]) : formatoNumero(r[clave] ?? 0)

const SEVERIDAD = {
  alta: { clase: 'border-accent-orange bg-accent-orange-50 text-accent-orange-800', etiqueta: 'Alta' },
  media: { clase: 'border-accent-yellow bg-accent-yellow-50 text-dark-800', etiqueta: 'Media' },
  baja: { clase: 'border-dark-300 bg-dark-50 text-dark-700', etiqueta: 'Baja' },
} as const
</script>

<template>
  <PanelSeccion
    titulo="Usuarios externos"
    :subtitulo="`Candidatos presentados por Freelance y Consultoras en ${periodo.desde ? 'el período' : 'todo el historial'}. Área y seniority no aplican: el análisis es por persona.`"
    :icono="UsersRound"
    tono="celeste"
    test-id="panel-externos"
  >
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
      <dl class="mb-6 grid grid-cols-[repeat(auto-fit,minmax(11rem,1fr))] gap-3">
        <div
          v-for="r in RESUMEN"
          :key="r.clave"
          class="rounded-xl border-l-4 bg-dark-50 px-4 py-3"
          :class="r.acento"
        >
          <dt class="text-xs font-semibold tracking-wide text-dark-500 uppercase">{{ r.nombre }}</dt>
          <dd class="mt-1 text-2xl font-extrabold tabular-nums" :class="TONOS[r.tono].texto">
            {{ valor(datos.resumen, r.clave, r.porcentaje) }}
          </dd>
        </div>
      </dl>

      <div v-if="alertas.length" class="mb-6" data-testid="externos-alertas">
        <h3 class="mb-2 text-sm font-bold text-dark-800">Alertas de gestión</h3>
        <ul class="grid grid-cols-[repeat(auto-fit,minmax(22rem,1fr))] gap-2">
          <li
            v-for="(a, i) in alertas"
            :key="`${a.usuario_id}-${a.tipo}-${i}`"
            class="flex gap-2 rounded-xl border-l-4 px-3 py-2 text-sm"
            :class="SEVERIDAD[a.severidad].clase"
          >
            <AlertTriangle class="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              <span class="mr-1 text-[11px] font-bold tracking-wide uppercase">{{ SEVERIDAD[a.severidad].etiqueta }} ·</span>
              <strong class="font-semibold">{{ a.externo }}:</strong> {{ a.mensaje }}
            </span>
          </li>
        </ul>
      </div>

      <h3 class="mb-2 text-sm font-bold text-dark-800">Comparativa por usuario externo</h3>
      <div class="overflow-x-auto rounded-xl border border-dark-200">
        <table class="w-full text-left text-sm" data-testid="externos-comparativa">
          <thead class="bg-dark-50 text-xs tracking-wide text-dark-500 uppercase">
            <tr>
              <th class="px-3 py-2.5 font-semibold">Usuario</th>
              <th class="px-3 py-2.5 font-semibold">Tipo</th>
              <th class="px-3 py-2.5 text-right font-semibold">Búsquedas asignadas</th>
              <th class="px-3 py-2.5 text-right font-semibold">Presentados</th>
              <th class="px-3 py-2.5 font-semibold">Tasa de avance</th>
              <th class="px-3 py-2.5 text-right font-semibold">Entrevista</th>
              <th class="px-3 py-2.5 text-right font-semibold">Contratados</th>
              <th class="px-3 py-2.5 text-right font-semibold">Descartados</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-dark-100 tabular-nums">
            <tr v-for="e in datos.externos" :key="e.usuario_id" class="transition-colors hover:bg-primary-50/40">
              <td class="px-3 py-2.5 font-semibold whitespace-nowrap text-dark-900">{{ e.nombre }}</td>
              <td class="px-3 py-2.5">
                <span class="rounded-full bg-dark-100 px-2 py-0.5 text-xs font-medium whitespace-nowrap text-dark-600">{{ e.tipo }}</span>
              </td>
              <td class="px-3 py-2.5 text-right">{{ formatoNumero(e.busquedas_asignadas) }}</td>
              <td class="px-3 py-2.5 text-right font-semibold text-dark-900">{{ formatoNumero(e.postulaciones) }}</td>
              <td class="px-3 py-2.5">
                <div class="flex items-center gap-2">
                  <div class="h-1.5 w-16 overflow-hidden rounded-full bg-dark-100" aria-hidden="true">
                    <div class="h-full rounded-full" :style="{ width: `${e.tasa_avance ?? 0}%`, backgroundColor: COLOR.celeste }"></div>
                  </div>
                  <span class="text-xs" :class="e.tasa_avance === null ? 'whitespace-nowrap text-dark-400' : 'font-semibold whitespace-nowrap text-dark-800'">
                    {{ formatoPorcentaje(e.tasa_avance) }}
                  </span>
                </div>
              </td>
              <td class="px-3 py-2.5 text-right">{{ formatoNumero(e.entrevista) }}</td>
              <td class="px-3 py-2.5 text-right font-semibold text-accent-green-800">{{ formatoNumero(e.contratados) }}</td>
              <td class="px-3 py-2.5 text-right text-dark-500">{{ formatoNumero(e.descartados) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </PanelSeccion>
</template>
