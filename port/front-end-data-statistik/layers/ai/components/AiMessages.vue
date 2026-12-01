<script setup lang="ts">
/** Transkrip percakapan Jakpar AI (`AiMessages` di features/ai/ai-messages.tsx v2). */
import { AlertTriangle } from "lucide-vue-next";
import type { Msg } from "../composables/useAi";

const props = defineProps<{ messages: Msg[]; busy?: boolean; error?: string | null; compact?: boolean }>();

const endRef = ref<HTMLDivElement | null>(null);
const last = computed(() => props.messages[props.messages.length - 1]);
const sig = computed(() => `${props.messages.length}:${last.value?.steps?.length ?? 0}:${last.value?.charts?.length ?? 0}:${last.value?.content.length ?? 0}`);
const gulir = () => endRef.value?.scrollIntoView({ behavior: "smooth", block: "end" });
onMounted(gulir);
watch(sig, gulir, { flush: "post" });
</script>

<template>
  <div class="transcript">
    <template v-for="(m, i) in messages" :key="i">
      <div v-if="m.role === 'user'" class="turn fade-up">
        <div class="msg-user">
          <div class="bubble">{{ m.content }}</div>
          <div class="msg-meta">
            <span class="chan-dot" style="background: var(--brand-sky)" />
            <span>Anda{{ m.mode === "bi" ? " · mode BI" : "" }}</span>
          </div>
        </div>
      </div>
      <div v-else class="turn fade-up">
        <div class="msg-bot">
          <div class="bot-ava mascot" aria-hidden="true"><AiJekateAvatar :size="30" /></div>
          <div class="bot-body">
            <div class="bot-name">
              <b>Jakpar AI</b>
              <span class="tag">{{ m.mode === "bi" ? "bi" : "ask" }}</span>
            </div>
            <AiSteps :steps="m.steps ?? []" :live="!!m.streaming" />
            <AiChartBoard :charts="m.charts ?? []" :compact="compact" />
            <div v-if="m.streaming && !m.content" class="think-body">
              <span class="dots"><i /><i /><i /></span>
              <span>{{ m.status ?? "Jakpar AI lagi ngulik datanya…" }}</span>
            </div>
            <AiGenerativeMessage v-if="m.content" :content="m.content" :streaming="false" />
            <div v-if="m.unverified?.length" class="unverified-note">
              <AlertTriangle />
              <span>Angka ini tidak ditemukan di hasil query, mohon dicek: <b>{{ m.unverified.join(", ") }}</b></span>
            </div>
          </div>
        </div>
      </div>
    </template>
    <div v-if="error && !last?.failed" class="err-banner fade-up">
      <AlertTriangle />
      <span>{{ error }}</span>
    </div>
    <div ref="endRef" />
  </div>
</template>
