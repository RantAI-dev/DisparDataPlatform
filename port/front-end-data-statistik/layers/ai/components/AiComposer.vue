<script setup lang="ts">
/** Komposer pertanyaan + pilihan mode Ask/BI (features/ai/ai-composer.tsx v2). */
import { ArrowUp, LayoutDashboard, MessageSquareText, Square } from "lucide-vue-next";
import type { InfoModel } from "../composables/useAi";
import type { AiMode } from "../utils/event-agen";

const props = defineProps<{ busy: boolean; placeholder?: string; mode: AiMode; model?: InfoModel | null }>();
const emit = defineEmits<{ send: [text: string]; stop: []; modeChange: [mode: AiMode] }>();

const text = ref("");
const textarea = ref<HTMLTextAreaElement | null>(null);

function submit() {
  const t = text.value.trim();
  if (!t || props.busy) return;
  emit("send", t);
  text.value = "";
  if (textarea.value) textarea.value.style.height = "auto";
}

function onInput(e: Event) {
  const el = e.target as HTMLTextAreaElement;
  text.value = el.value;
  el.style.height = "auto";
  el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
}

function handleKey(e: KeyboardEvent) {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    submit();
  }
}

const teksModel = computed(() => (props.model ? (props.model.configured ? props.model.model : "LLM belum dikonfigurasi") : "…"));
</script>

<template>
  <div class="composer-wrap">
    <div class="composer-inner">
      <div class="composer">
        <textarea
          ref="textarea"
          :value="text"
          rows="1"
          :placeholder="placeholder ?? (mode === 'bi' ? 'Topik apa yang ingin dianalisis? mis. “wisman 2024–2026”' : 'Tanya data pariwisata Jakarta…')"
          aria-label="Pesan untuk Jakpar AI"
          @input="onInput"
          @keydown="handleKey"
        />
        <div class="composer-bar">
          <div class="mode-toggle" role="radiogroup" aria-label="Mode">
            <button
              type="button"
              role="radio"
              :aria-checked="mode === 'ask'"
              :class="mode === 'ask' ? 'on' : ''"
              title="Ask — jawaban langsung dengan angka, grafik bila membantu"
              @click="emit('modeChange', 'ask')"
            >
              <MessageSquareText /> Ask
            </button>
            <button
              type="button"
              role="radio"
              :aria-checked="mode === 'bi'"
              :class="mode === 'bi' ? 'on' : ''"
              title="BI — susun mini-dashboard: KPI + beberapa grafik + insight"
              @click="emit('modeChange', 'bi')"
            >
              <LayoutDashboard /> BI
            </button>
          </div>

          <button v-if="busy" type="button" aria-label="Hentikan" class="send-btn stop" @click="emit('stop')">
            Stop <Square />
          </button>
          <button v-else type="button" :disabled="busy || !text.trim()" aria-label="Kirim" class="send-btn" @click="submit">
            Kirim <ArrowUp />
          </button>
        </div>
      </div>
      <div class="composer-hint">
        <span><span class="kbd">⏎</span> kirim</span>
        <span><span class="kbd">⇧⏎</span> baris baru</span>
        <span style="margin-left: auto">{{ teksModel }} · {{ mode === "bi" ? "BI: dashboard + insight" : "Ask: jawaban + grafik" }} · read-only</span>
      </div>
    </div>
  </div>
</template>
