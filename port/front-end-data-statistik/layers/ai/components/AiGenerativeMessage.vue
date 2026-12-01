<script setup lang="ts">
/**
 * Jawaban agen (`GenerativeMessage` di features/ai/generative-ui.tsx v2): markdown + blok ```ui.
 * `v-html` hanya untuk hasil `renderMd`, yang meng-escape semua teks LLM sebelum menyisipkan tag
 * tetapnya sendiri (lihat utils/markdown.ts).
 */
import { parseSegments, renderMd } from "../utils/markdown";

const props = defineProps<{ content: string; onAction?: (value: string) => void; streaming?: boolean }>();

const segments = computed(() => parseSegments(props.content));
const html = computed(() => segments.value.map((seg) => (seg.kind === "md" ? renderMd(seg.text) : "")));
const showCursor = computed(() => {
  const lastKind = segments.value[segments.value.length - 1]?.kind;
  return props.streaming && (lastKind === "md" || segments.value.length === 0);
});
</script>

<template>
  <div class="prose" style="position: relative">
    <template v-for="(seg, i) in segments" :key="i">
      <div v-if="seg.kind === 'md' && seg.text.trim()" class="prose" v-html="html[i]" />
      <template v-else-if="seg.kind === 'uiPartial'">
        <div v-if="streaming" class="gu-composing"><span class="dots"><i /><i /><i /></span>Menyusun interface…</div>
        <pre v-else class="code-block"><code>{{ seg.text }}</code></pre>
      </template>
      <pre v-else-if="seg.kind === 'code'" class="code-block"><code>{{ seg.text }}</code></pre>
      <div v-else-if="seg.kind === 'ui'" class="gu-wrap">
        <AiGenerativeComponent v-for="(c, j) in seg.comps" :key="j" :c="c" :on-action="onAction" />
      </div>
    </template>
    <span v-if="showCursor" class="cursor" />
  </div>
</template>
