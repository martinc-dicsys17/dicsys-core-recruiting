<script setup lang="ts">
import { BriefcaseBusiness, Clock, PauseCircle, UserCheck } from '@lucide/vue'
import { computed } from 'vue'

import { formatoNumero, formatoPorcentaje, plural } from '../filtros'
import { detalleCancelacion, detalleCierre, detalleIngresos, totalCerradas, totalIngresos } from '../presentacion'
import type { Gerencial, MetricasDashboard } from '../types'
import AnalisisExternos from './AnalisisExternos.vue'
import EvolucionYVolumen from './EvolucionYVolumen.vue'
import PanelCancelacion from './PanelCancelacion.vue'
import PanelEmbudo from './PanelEmbudo.vue'
import TarjetaIndicador from './TarjetaIndicador.vue'

/**
 * Manager Dashboard (rol Administrador): lectura ejecutiva. Primero los resultados del período (búsquedas, ingresos,
 * cierre y cancelación), después las tendencias por mes, el equipo externo y, al final, el detalle operativo (embudo,
 * dónde están hoy las postulaciones y cancelación). Todo sale de la misma respuesta de la API, que manda `gerencial`
 * solo a ese rol, y del análisis de externos, que exige administrador.
 */
const props = defineProps<{ datos: MetricasDashboard; gerencial: Gerencial }>()

const cierre = computed(() => props.datos.tiempo_cierre)
const cancelacion = computed(() => props.datos.cancelacion)
const ingresos = computed(() => totalIngresos(props.gerencial))
const cerradas = computed(() => totalCerradas(props.gerencial))
const diasRedondeados = computed(() => (cierre.value.promedio_dias === null ? null : Math.round(cierre.value.promedio_dias)))

const GRUPO = 'mb-3 flex items-center gap-3 text-xs font-bold tracking-[0.12em] text-dark-500 uppercase'
</script>

<template>
  <div class="space-y-9" data-testid="vista-manager">
    <section aria-labelledby="grupo-resultados">
      <h2 id="grupo-resultados" :class="GRUPO">
        Resultados del período <span class="h-px flex-1 bg-dark-200" aria-hidden="true"></span>
      </h2>
      <div class="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <TarjetaIndicador
          titulo="Búsquedas abiertas"
          :icono="BriefcaseBusiness"
          tono="marca"
          :valor="formatoNumero(cancelacion.busquedas_abiertas)"
          :detalle="`${plural(cerradas, 'cerrada', 'cerradas')} con éxito (Ganadas) en el período`"
          :ayuda="gerencial.criterio_volumen"
          test-id="kpi-busquedas-abiertas"
        />
        <TarjetaIndicador
          titulo="Ingresos concretados"
          :icono="UserCheck"
          tono="verde"
          :valor="formatoNumero(ingresos)"
          :detalle="detalleIngresos(gerencial)"
          :ayuda="gerencial.criterio_ingresos"
          test-id="kpi-ingresos"
        />
        <TarjetaIndicador
          titulo="Tiempo promedio de cierre"
          :icono="Clock"
          tono="violeta"
          :valor="diasRedondeados === null ? null : formatoNumero(diasRedondeados)"
          :unidad="diasRedondeados === 1 ? 'día' : 'días'"
          :detalle="detalleCierre(datos)"
          :ayuda="cierre.criterio"
          test-id="kpi-cierre"
        />
        <TarjetaIndicador
          titulo="Tasa de cancelación"
          :icono="PauseCircle"
          tono="naranja"
          :valor="cancelacion.tasa === null ? null : formatoPorcentaje(cancelacion.tasa)"
          :detalle="detalleCancelacion(datos)"
          :ayuda="cancelacion.criterio"
          test-id="kpi-cancelacion"
        />
      </div>
    </section>

    <section aria-labelledby="grupo-tendencias">
      <h2 id="grupo-tendencias" :class="GRUPO">
        Tendencias por mes <span class="h-px flex-1 bg-dark-200" aria-hidden="true"></span>
      </h2>
      <EvolucionYVolumen :datos="datos" :gerencial="gerencial" />
    </section>

    <section aria-labelledby="grupo-equipo">
      <h2 id="grupo-equipo" :class="GRUPO">
        Equipo externo <span class="h-px flex-1 bg-dark-200" aria-hidden="true"></span>
      </h2>
      <AnalisisExternos :periodo="datos.filtros.periodo" />
    </section>

    <section aria-labelledby="grupo-operacion">
      <h2 id="grupo-operacion" :class="GRUPO">
        Detalle operativo <span class="h-px flex-1 bg-dark-200" aria-hidden="true"></span>
      </h2>
      <div class="grid grid-cols-1 items-stretch gap-6 xl:grid-cols-3">
        <PanelEmbudo :embudo="datos.embudo" clase-embudo="xl:col-span-2" />
        <PanelCancelacion class="xl:col-span-3" :cancelacion="cancelacion" />
      </div>
    </section>
  </div>
</template>
