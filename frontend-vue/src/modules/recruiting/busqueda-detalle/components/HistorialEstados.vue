<script setup lang="ts">
import { History } from '@lucide/vue'

import { etiquetaCategoria } from '../../busquedas/motivos'
import { claseEstado, formatearFechaHora } from '../presentacion'
import type { MovimientoEstado } from '../types'

/**
 * Historial de estados de la búsqueda: cada cambio (alta, suspensión, reapertura, cancelación, cierre) con el estado
 * anterior y el nuevo, la fecha y hora, quién lo hizo y el motivo. Del más antiguo al más reciente.
 */
defineProps<{
  movimientos: MovimientoEstado[]
  cargando: boolean
  error: boolean
}>()

function detalle(m: MovimientoEstado): string {
  if (m.estado_nuevo === 'Ganada' && m.cierre === 'vacantes_cubiertas') return 'Cierre automático: se cubrieron todas las vacantes'
  if (m.estado_nuevo === 'Ganada' && m.cierre === 'anticipado') return 'Cierre anticipado con vacantes pendientes'
  if (m.estado_anterior === null) return 'Alta de la búsqueda'
  if (m.estado_anterior === 'Suspendida' && m.estado_nuevo === 'Abierta') return 'Reapertura'
  return ''
}
</script>

<template>
  <div class="bg-white rounded-2xl border border-dark-100 shadow-soft p-6" data-testid="historial-estados">
    <h2 class="text-base font-bold text-dark-900 pb-2 mb-4 border-b border-dark-100 flex items-center gap-2">
      <History class="w-4 h-4 text-primary-600" />
      <span>Historial de estados</span>
    </h2>

    <p v-if="cargando" class="text-xs text-dark-500" role="status">Cargando historial...</p>
    <p v-else-if="error" class="text-xs text-rose-600" data-testid="historial-estados-error">No se pudo cargar el historial de la búsqueda.</p>
    <p v-else-if="!movimientos.length" class="text-xs text-dark-500" data-testid="historial-estados-vacio">
      Esta búsqueda todavía no tiene cambios de estado registrados.
    </p>
    <ol v-else class="space-y-3">
      <li
        v-for="m in movimientos"
        :key="m.id"
        class="rounded-xl border border-dark-100 bg-dark-50/50 px-4 py-3 text-sm"
        data-testid="movimiento-estado"
      >
        <div class="flex flex-wrap items-center gap-2">
          <span v-if="m.estado_anterior" class="px-2 py-0.5 text-xs font-semibold rounded-lg border" :class="claseEstado(m.estado_anterior)">{{
            m.estado_anterior
          }}</span>
          <span v-else class="text-xs text-dark-400">Nueva</span>
          <span class="text-dark-400">→</span>
          <span class="px-2 py-0.5 text-xs font-semibold rounded-lg border" :class="claseEstado(m.estado_nuevo)">{{ m.estado_nuevo }}</span>
          <span v-if="detalle(m)" class="text-xs font-medium text-dark-600">· {{ detalle(m) }}</span>
        </div>
        <p class="mt-1.5 text-xs text-dark-500">
          <span class="font-mono">{{ formatearFechaHora(m.fecha_cambio) }}</span>
          <span> · {{ m.usuario_nombre || 'Usuario no identificado' }}</span>
        </p>
        <p v-if="m.motivo_categoria" class="mt-1 text-xs text-dark-700">
          <span class="font-semibold">Motivo:</span> {{ etiquetaCategoria(m.motivo_categoria) }}
        </p>
        <p v-if="m.motivo_descripcion && m.cierre !== 'vacantes_cubiertas'" class="mt-0.5 text-xs text-dark-700 whitespace-pre-line">{{ m.motivo_descripcion }}</p>
      </li>
    </ol>
  </div>
</template>
