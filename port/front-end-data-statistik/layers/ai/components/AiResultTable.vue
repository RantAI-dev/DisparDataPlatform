<script setup lang="ts">
/** Tabel hasil query satu langkah, 10 baris pertama (`ResultTable` di features/ai/chart-view.tsx v2). */
const props = defineProps<{ columns: string[]; rows: Record<string, unknown>[]; title?: string }>();
const shown = computed(() => props.rows.slice(0, 10));
</script>

<template>
  <div class="chart-card fade-up">
    <div class="chart-head">
      <span class="cdot" />
      <span class="title">{{ title ?? "Tabel hasil" }}</span>
      <span class="badge dim">{{ rows.length }} baris</span>
    </div>
    <div class="overflow-x-auto" style="max-height: 320px">
      <table class="gu-table" style="border-radius: 0; border: 0">
        <thead>
          <tr>
            <th v-for="c in columns" :key="c">{{ c }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in shown" :key="i">
            <td v-for="c in columns" :key="c">{{ String(r[c] ?? "") }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="rows.length > shown.length" class="px-4 py-2 text-[10px] text-gray-400 text-right">+{{ rows.length - shown.length }} baris lainnya…</p>
  </div>
</template>
