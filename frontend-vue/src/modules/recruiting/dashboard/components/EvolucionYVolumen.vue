<script setup lang="ts">
import { BarChart3, Filter, Timer, UserCheck } from '@lucide/vue'
import { computed } from 'vue'

import { formatoDias, formatoNumero, formatoPorcentaje, unidadAgrupacion } from '../filtros'
import { COLOR } from '../paleta'
import { puntosIngresos, serieCierre, seriesConversion, seriesVolumen } from '../presentacion'
import type { Gerencial, MetricasDashboard } from '../types'
import GraficoBarrasAgrupadas from './GraficoBarrasAgrupadas.vue'
import GraficoLineas from './GraficoLineas.vue'
import GraficoMensual from './GraficoMensual.vue'
import PanelSeccion from './PanelSeccion.vue'

/**
 * Tendencias del Manager Dashboard: volumen de búsquedas, ingresos concretados y evolución por mes del tiempo de cierre
 * y del embudo. Solo para el rol Administrador (el backend le manda `gerencial` a ese rol). Mismos filtros que el resto.
 */
const props = defineProps<{ datos: MetricasDashboard; gerencial: Gerencial }>()

const volumen = computed(() => seriesVolumen(props.gerencial))
const hayVolumen = computed(() => props.gerencial.volumen.some((v) => v.abiertas || v.cerradas || v.canceladas || v.suspendidas))
const unidad = computed(() => unidadAgrupacion(props.datos.filtros.agrupacion))
const cierre = computed(() => serieCierre(props.datos))
const conversion = computed(() => seriesConversion(props.datos))
const formatoDiasCorto = (v: number) => formatoDias(v).replace(' días', ' d').replace(' día', ' d')
const formatoPct = (v: number) => formatoPorcentaje(v)
</script>

<template>
  <div class="grid grid-cols-1 items-stretch gap-6 lg:grid-cols-2" data-testid="metricas-evolucion">
    <PanelSeccion
      titulo="Volumen de búsquedas"
      subtitulo="Abiertas, cerradas, canceladas y suspendidas por mes"
      :icono="BarChart3"
      tono="marca"
      :ayuda="gerencial.criterio_volumen"
      test-id="panel-volumen"
    >
      <GraficoBarrasAgrupadas
        :meses="volumen.meses"
        :series="volumen.series"
        :hay-datos="hayVolumen"
        vacio="Sin datos: no hay búsquedas en el período."
        test-id="grafico-volumen"
      />
      <p class="mt-3 text-xs text-dark-500">Las canceladas y las suspendidas se cuentan en su mes de apertura: el sistema no guarda la fecha en que cambiaron de estado.</p>
    </PanelSeccion>

    <PanelSeccion
      titulo="Ingresos concretados"
      subtitulo="Personas que ingresaron por mes"
      :icono="UserCheck"
      tono="verde"
      :ayuda="gerencial.criterio_ingresos"
      test-id="panel-ingresos"
    >
      <GraficoMensual
        :puntos="puntosIngresos(gerencial)"
        :formato="formatoNumero"
        nombre-valor="Ingresos"
        :hay-datos="gerencial.ingresos.some((m) => m.ingresos > 0)"
        vacio="Sin datos: nadie ingresó en el período."
        :color="COLOR.verde"
        test-id="grafico-ingresos"
      />
    </PanelSeccion>

    <PanelSeccion
      titulo="Evolución del tiempo promedio de cierre"
      :subtitulo="`Promedio de días por ${unidad} de cierre (fecha del cierre)`"
      :icono="Timer"
      tono="violeta"
      :ayuda="datos.tiempo_cierre.criterio"
      test-id="panel-evolucion-cierre"
    >
      <GraficoLineas
        :meses="cierre.meses"
        :series="cierre.series"
        :formato="formatoDiasCorto"
        :hay-datos="datos.tiempo_cierre.busquedas_cerradas > 0"
        vacio="Sin datos: ninguna búsqueda se cerró con éxito en el período."
        test-id="grafico-evolucion-cierre"
      />
    </PanelSeccion>

    <PanelSeccion
      titulo="Evolución del embudo de conversión"
      :subtitulo="`Tasa de paso entre etapas, por ${unidad} en que la postulación entró al proceso`"
      :icono="Filter"
      tono="celeste"
      :ayuda="datos.embudo.criterio"
      test-id="panel-evolucion-embudo"
    >
      <GraficoLineas
        v-if="datos.embudo.conversion_disponible"
        :meses="conversion.meses"
        :series="conversion.series"
        :formato="formatoPct"
        :maximo="100"
        :hay-datos="datos.embudo.postulaciones > 0"
        vacio="Sin datos: no hay postulaciones iniciadas en el período."
        test-id="grafico-evolucion-embudo"
      />
      <p v-else class="rounded-xl bg-dark-50 px-4 py-6 text-center text-sm text-dark-500">{{ datos.embudo.motivo_no_disponible }}</p>
    </PanelSeccion>
  </div>
</template>
