<script setup lang="ts">
/** Satu komponen dari blok ```ui jawaban agen (`Component` di features/ai/generative-ui.tsx v2). */
import type { Comp } from "../utils/markdown";

defineProps<{ c: Comp; onAction?: (value: string) => void }>();

const TONE_VAR: Record<string, string> = {
  sky: "var(--brand-sky)",
  green: "var(--accent-green)",
  amber: "var(--accent-orange)",
  red: "var(--destructive)",
  purple: "var(--accent-purple)",
  dim: "var(--muted-foreground)",
};
const toneVar = (t?: string) => TONE_VAR[t || ""] || TONE_VAR.sky;
const asText = (v: unknown) => (typeof v === "string" ? v : v == null ? "" : String(v));
type Item = { label?: string; value?: string; tone?: string; k?: string; v?: string };
const item = (it: unknown) => it as Item;
const badgeTone = (t?: string) => ((["green", "sky", "amber", "red", "dim"] as const).includes(t as never) ? t : "sky");
</script>

<template>
  <div v-if="c.type === 'heading'" class="gu-heading">{{ asText(c.text) }}</div>
  <div v-else-if="c.type === 'text'" class="prose">{{ asText(c.text) }}</div>
  <hr v-else-if="c.type === 'divider'" class="gu-hr" />
  <div v-else-if="c.type === 'card'" class="gu-card" :style="{ '--gu-accent': toneVar(c.tone) }">
    <div v-if="c.title" class="gu-card-title"><span class="cdot" />{{ c.title }}</div>
    <AiGenerativeComponent v-for="(child, i) in c.children || []" :key="i" :c="child" :on-action="onAction" />
  </div>
  <div v-else-if="c.type === 'metrics'" class="stat-strip">
    <div v-for="(it, i) in c.items || []" :key="i" class="stat-cell">
      <div class="s-fig" :style="{ color: item(it).tone ? toneVar(item(it).tone) : undefined }">{{ asText(item(it).value) }}</div>
      <div class="s-lab">{{ asText(item(it).label) }}</div>
    </div>
  </div>
  <div v-else-if="c.type === 'keyvalue'" class="kv">
    <div v-for="(it, i) in c.items || []" :key="i" class="kv-row">
      <span class="k">{{ asText(item(it).k) }}</span>
      <span class="v">{{ asText(item(it).v) }}</span>
    </div>
  </div>
  <table v-else-if="c.type === 'table'" class="gu-table">
    <thead v-if="c.columns && c.columns.length > 0">
      <tr>
        <th v-for="(col, i) in c.columns" :key="i">{{ asText(col) }}</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="(row, i) in c.rows || []" :key="i">
        <td v-for="(cell, j) in row || []" :key="j">{{ asText(cell) }}</td>
      </tr>
    </tbody>
  </table>
  <div v-else-if="c.type === 'list'" class="prose">
    <ul>
      <li v-for="(it, i) in c.items || []" :key="i">{{ asText(it) }}</li>
    </ul>
  </div>
  <div v-else-if="c.type === 'badges'" class="chips">
    <span v-for="(it, i) in c.items || []" :key="i" :class="'badge ' + badgeTone(item(it).tone)"><span class="bd" /> {{ asText(item(it).label) }}</span>
  </div>
  <div v-else-if="c.type === 'callout'" class="gu-callout" :style="{ '--gu-accent': toneVar(c.tone) }">{{ asText(c.text) }}</div>
  <div v-else-if="c.type === 'choices'">
    <div v-if="c.prompt" class="gu-choice-prompt">{{ c.prompt }}</div>
    <div class="gu-choices">
      <button v-for="(o, i) in c.options || []" :key="i" class="cchip active" :disabled="!onAction" @click="onAction?.(o.value || o.label)">{{ o.label }}</button>
    </div>
  </div>
  <div v-else-if="c.type === 'sparkles'" class="ce-mark mascot" style="width: 56px; height: 56px">
    <AiJekateAvatar :size="56" />
  </div>
</template>
