<script setup lang="ts">
/** KPI dikumpulkan dalam satu baris, grafik lain di grid (`ChartBoard` di features/ai/spec-chart.tsx v2). */
import type { ChartSpec } from "../utils/event-agen";

const props = defineProps<{ charts: ChartSpec[]; compact?: boolean }>();
const kpis = computed(() => props.charts.filter((c) => c.kind === "kpi"));
const rest = computed(() => props.charts.filter((c) => c.kind !== "kpi"));
</script>

<template>
  <div v-if="charts.length" class="chart-board">
    <div v-if="kpis.length" class="kpi-row">
      <AiSpecChart v-for="c in kpis" :key="c.id" :spec="c" />
    </div>
    <div v-if="rest.length" :class="`chart-grid ${!compact && rest.length > 1 ? 'two' : ''}`">
      <AiSpecChart v-for="c in rest" :key="c.id" :spec="c" />
    </div>
  </div>
</template>
