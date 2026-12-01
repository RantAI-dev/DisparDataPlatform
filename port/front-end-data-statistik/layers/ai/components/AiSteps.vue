<script setup lang="ts">
/** Daftar "Langkah kerja" agen (`Steps` di features/ai/ai-messages.tsx v2). */
import { ChevronRight, Database } from "lucide-vue-next";
import type { Step } from "../composables/useAi";

const props = defineProps<{ steps: Step[]; live: boolean }>();

const open = ref(true);
// Tutup otomatis setelah jawaban selesai supaya transkrip ringkas.
watch(
  () => props.live,
  (live, wasLive) => {
    if (wasLive && !live) open.value = false;
  },
);
const failed = computed(() => props.steps.filter((s) => s.status === "error").length);
</script>

<template>
  <div v-if="steps.length" class="activity fade-up">
    <button type="button" :class="`act-head ${open ? 'open' : ''}`" @click="open = !open">
      <ChevronRight class="chev" />
      <Database class="size-3.5 text-[color:var(--brand-sky)]" />
      <span class="act-label">Langkah kerja</span>
      <span class="act-sub">· {{ steps.length }} langkah{{ failed ? ` · ${failed} diperbaiki` : "" }}</span>
    </button>
    <div v-if="open" class="act-list">
      <AiStepRow v-for="s in steps" :key="s.id" :s="s" />
    </div>
  </div>
</template>
