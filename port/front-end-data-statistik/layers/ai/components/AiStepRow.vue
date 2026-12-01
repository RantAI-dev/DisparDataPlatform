<script setup lang="ts">
/** Satu langkah tool agen, bisa dibuka untuk SQL/galat/tabel (`StepRow` di features/ai/ai-messages.tsx v2). */
import { AlertTriangle, BarChart3, Check, ChevronRight, Database, Loader2, Search, TableProperties, X } from "lucide-vue-next";
import type { Step } from "../composables/useAi";

const props = defineProps<{ s: Step }>();

const TOOL_ICON: Record<string, typeof Database> = {
  search_data: Search,
  describe_table: TableProperties,
  run_sql: Database,
  make_chart: BarChart3,
};

const open = ref(false);
const Icon = computed(() => TOOL_ICON[props.s.tool] ?? Database);
const hasDetail = computed(() => !!(props.s.sql || props.s.error || props.s.rows?.length || props.s.tables?.length));
</script>

<template>
  <div class="step-row">
    <button type="button" :class="`step-head ${open ? 'open' : ''}`" @click="hasDetail && (open = !open)">
      <ChevronRight v-if="hasDetail" class="chev" />
      <span v-else style="width: 12px" />
      <component :is="Icon" class="step-ico" />
      <span class="step-label">{{ s.label }}</span>
      <span class="step-meta">
        <Loader2 v-if="s.status === 'running'" class="spin" />
        <span v-else-if="s.status === 'error'" class="badge red"><X /> gagal</span>
        <span v-else-if="s.rowCount != null" class="badge green"><Check /> {{ s.rowCount.toLocaleString("id-ID") }} baris</span>
        <span v-else-if="s.tables" class="badge sky"><Check /> {{ s.tables.length }} tabel</span>
        <span v-else class="badge green"><Check /></span>
      </span>
    </button>
    <div v-if="open" class="step-body">
      <div v-if="s.error" class="err-banner" style="margin: 0">
        <AlertTriangle />
        <span>{{ s.error }}</span>
      </div>
      <pre v-if="s.sql" class="sql-pre">{{ s.sql }}</pre>
      <div v-if="s.tables?.length" class="ds-list" style="border-radius: 0; border: 0">
        <div v-for="t in s.tables" :key="t.fq" class="ds-item">
          <span class="cdot" />
          <span class="ds-name">{{ t.title ?? t.fq }}</span>
          <span class="ds-tier">{{ t.fq }}</span>
          <span class="ds-rows">{{ t.rows.toLocaleString("id-ID") }} baris</span>
        </div>
      </div>
      <AiResultTable v-if="s.rows?.length && s.columns" :columns="s.columns" :rows="s.rows" title="Hasil query" />
    </div>
  </div>
</template>
