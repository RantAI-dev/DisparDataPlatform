<script setup lang="ts">
/**
 * Satu `ChartSpec` dari agen (`SpecChart` di features/ai/spec-chart.tsx v2): KPI, tabel, atau grafik
 * ECharts, dengan tombol lihat SQL dan unduh CSV. Opsi grafik dari `opsiSpecChart` (fungsi murni).
 */
import { Code2, Download } from "lucide-vue-next";
import type { ChartSpec } from "../utils/event-agen";
import { downloadCsvSpec, formatterSpec, numSpec, opsiSpecChart, prettySpec, strSpec, tinggiSpecChart } from "../utils/spec-chart";

const props = defineProps<{ spec: ChartSpec }>();
const showSql = ref(false);

const option = computed(() => (props.spec.kind === "kpi" || props.spec.kind === "table" ? null : opsiSpecChart(props.spec)));
const tall = computed(() => tinggiSpecChart(props.spec));
const fmt = computed(() => formatterSpec(props.spec.format));

// KPI: nilai utama y[0], pembanding y[1] (persen bila namanya memuat "persen"/"pct").
const kpi = computed(() => {
  const s = props.spec;
  const r = s.rows[0] ?? {};
  const cmp = s.y[1] ? r[s.y[1]] : undefined;
  return {
    main: fmt.value(r[s.y[0]!]),
    cmp: cmp === undefined ? undefined : formatterSpec(s.y[1]!.includes("persen") || s.y[1]!.includes("pct") ? "percent" : s.format)(cmp),
  };
});
</script>

<template>
  <div v-if="spec.kind === 'kpi'" class="kpi-card fade-up">
    <div class="kpi-label">{{ spec.title }}</div>
    <div class="kpi-value">{{ kpi.main }}</div>
    <div v-if="kpi.cmp !== undefined" class="kpi-sub">{{ prettySpec(spec.y[1]!) }}: <b>{{ kpi.cmp }}</b></div>
    <div v-else-if="spec.subtitle" class="kpi-sub">{{ spec.subtitle }}</div>
  </div>
  <div v-else class="chart-card fade-up">
    <div class="chart-head">
      <span class="cdot" />
      <span class="title">{{ spec.title }}<span v-if="spec.subtitle" class="chart-sub"> · {{ spec.subtitle }}</span></span>
      <span class="chart-tools">
        <button type="button" title="Lihat SQL" :class="showSql ? 'on' : ''" @click="showSql = !showSql">
          <Code2 />
        </button>
        <button type="button" title="Unduh CSV" @click="downloadCsvSpec(spec)">
          <Download />
        </button>
      </span>
    </div>
    <pre v-if="showSql" class="sql-pre" style="margin: 0; border-radius: 0">{{ spec.sql }}</pre>
    <div v-if="spec.kind === 'table'" class="overflow-auto" style="max-height: 340px">
      <table class="gu-table" style="border-radius: 0; border: 0">
        <thead>
          <tr>
            <th v-for="c in spec.columns" :key="c">{{ prettySpec(c) }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in spec.rows.slice(0, 200)" :key="i">
            <td
              v-for="c in spec.columns"
              :key="c"
              :style="numSpec(r[c]) != null ? { textAlign: 'right', fontVariantNumeric: 'tabular-nums' } : undefined"
            >{{ spec.y.includes(c) ? fmt(r[c]) : strSpec(r[c]) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-else :style="{ height: `${tall}px`, padding: '6px 8px 8px' }">
      <EChart :option="option!" height="100%" />
    </div>
  </div>
</template>
