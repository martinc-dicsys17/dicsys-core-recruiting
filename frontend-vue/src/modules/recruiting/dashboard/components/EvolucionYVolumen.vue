<script setup lang="ts">
import { computed } from 'vue'

import { formatoDias, formatoNumero, formatoPorcentaje } from '../filtros'
import { puntosIngresos, serieCierre, seriesConversion, seriesVolumen } from '../presentacion'
import type { Gerencial, MetricasDashboard } from '../types'
import AyudaMetrica from './AyudaMetrica.vue'
import GraficoBarrasAgrupadas from './GraficoBarrasAgrupadas.vue'
import GraficoLineas from './GraficoLineas.vue'
import GraficoMensual from './GraficoMensual.vue'

/**
 * Volumen de búsquedas, ingresos concretados y evolución por mes del tiempo de cierre y del embudo. Solo para la cuenta
 * el rol Administrador (Manager Dashboard): el backend le manda `gerencial` a ese rol. Mismos filtros que el resto del dashboard.
 */
const props = defineProps<{ datos: MetricasDashboard; gerencial: Gerencial }>()

const TARJETA = 'rounded-2xl border border-dark-100 bg-white p-6 shadow-soft'
const volumen = computed(() => seriesVolumen(props.gerencial))
const hayVolumen = computed(() => props.gerencial.volumen.some((v) => v.abiertas || v.cerradas || v.canceladas))
const cierre = computed(() => serieCierre(props.datos))
const conversion = computed(() => seriesConversion(props.datos))
const formatoDiasCorto = (v: number) => formatoDias(v).replace(' días', ' d').replace(' día', ' d')
const formatoPct = (v: number) => formatoPorcentaje(v)
</script>

<template>
  <div class="grid grid-cols-[repeat(auto-fit,minmax(28rem,1fr))] gap-6" data-testid="metricas-evolucion">
    <section :class="TARJETA" aria-labelledby="titulo-volumen" data-testid="panel-volumen">
      <header class="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 id="titulo-volumen" class="text-lg font-semibold text-dark-900">Volumen de búsquedas</h2>
          <p class="text-sm text-dark-500">Abiertas, cerradas y canceladas por mes</p>
        </div>
        <AyudaMetrica :texto="gerencial.criterio_volumen" titulo="Volumen de búsquedas" />
      </header>
      <GraficoBarrasAgrupadas
        :meses="volumen.meses"
        :series="volumen.series"
        :hay-datos="hayVolumen"
        vacio="Sin datos: no hay búsquedas en el período."
        test-id="grafico-volumen"
      />
      <p class="mt-3 text-xs text-dark-500">Las canceladas se cuentan en su mes de apertura: el sistema no guarda la fecha de la cancelación.</p>
    </section>

    <section :class="TARJETA" aria-labelledby="titulo-ingresos" data-testid="panel-ingresos">
      <header class="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 id="titulo-ingresos" class="text-lg font-semibold text-dark-900">Ingresos concretados</h2>
          <p class="text-sm text-dark-500">Personas que ingresaron por mes</p>
        </div>
        <AyudaMetrica :texto="gerencial.criterio_ingresos" titulo="Ingresos concretados" />
      </header>
      <GraficoMensual
        :puntos="puntosIngresos(gerencial)"
        :formato="formatoNumero"
        nombre-valor="Ingresos"
        :hay-datos="gerencial.ingresos.some((m) => m.ingresos > 0)"
        vacio="Sin datos: nadie ingresó en el período."
        test-id="grafico-ingresos"
      />
    </section>

    <section :class="TARJETA" aria-labelledby="titulo-evolucion-cierre" data-testid="panel-evolucion-cierre">
      <header class="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 id="titulo-evolucion-cierre" class="text-lg font-semibold text-dark-900">Evolución del tiempo promedio de cierre</h2>
          <p class="text-sm text-dark-500">Promedio de días por mes de cierre</p>
        </div>
        <AyudaMetrica :texto="datos.tiempo_cierre.criterio" titulo="Tiempo promedio de cierre" />
      </header>
      <GraficoLineas
        :meses="cierre.meses"
        :series="cierre.series"
        :formato="formatoDiasCorto"
        :hay-datos="datos.tiempo_cierre.busquedas_cerradas > 0"
        vacio="Sin datos: ninguna búsqueda se cerró con éxito en el período."
        test-id="grafico-evolucion-cierre"
      />
    </section>

    <section :class="TARJETA" aria-labelledby="titulo-evolucion-embudo" data-testid="panel-evolucion-embudo">
      <header class="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 id="titulo-evolucion-embudo" class="text-lg font-semibold text-dark-900">Evolución del embudo de conversión</h2>
          <p class="text-sm text-dark-500">Tasa de paso entre etapas, por mes de postulación</p>
        </div>
        <AyudaMetrica :texto="datos.embudo.criterio" titulo="Embudo de conversión" />
      </header>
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
      <p v-else class="text-sm text-dark-500">{{ datos.embudo.motivo_no_disponible }}</p>
    </section>
  </div>
</template>
