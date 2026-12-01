<script setup lang="ts">
/** Tombol melayang + panel chat Jakpar AI (features/ai/ai-dock.tsx v2). Percakapannya sendiri, terpisah dari /ai. */
import { Plus, X } from "lucide-vue-next";
import { useAi } from "../composables/useAi";

const open = ref(false);
const c = useAi();
const { messages, busy, error, mode, model } = c;
</script>

<template>
  <button v-if="!open" aria-label="Buka Jakpar AI" class="ai-dock-btn" title="Tanya Jakpar AI" @click="open = true">
    <AiJekateAvatar :size="44" />
  </button>
  <div v-else class="ai-shell">
    <div class="ai-dock-panel">
      <div class="ai-dock-head">
        <div class="ai-ava mascot">
          <AiJekateAvatar :size="32" />
        </div>
        <div>
          <div class="title">Jakpar AI</div>
          <div class="sub">{{ mode === "bi" ? "BI mode" : "Ask mode" }} · read-only</div>
        </div>
        <button class="close" aria-label="Tutup" title="Tutup" @click="open = false">
          <X class="size-4" />
        </button>
      </div>

      <div class="ai-dock-body">
        <div v-if="messages.length === 0" class="chat-empty" style="padding: 32px 18px">
          <div class="ce-mark mascot" style="width: 72px; height: 72px">
            <AiJekateAvatar :size="72" />
          </div>
          <div>
            <h2 style="font-size: 18px">Halo, aye Jakpar AI! 👋</h2>
            <p>Tanya data Dispar — aye cariin tabelnya, jalanin query, terus bikin grafiknya.</p>
          </div>
        </div>
        <div v-else class="transcript" style="padding: 16px 14px 8px; max-width: 100%">
          <AiMessages :messages="messages" :busy="busy" :error="error" compact />
          <div v-if="messages.length > 0" style="display: flex; justify-content: center; padding-top: 6px">
            <button type="button" class="cchip active" title="Mulai baru" @click="c.newChat">
              <Plus class="size-3" /> Chat baru
            </button>
          </div>
        </div>
      </div>

      <div class="ai-dock-foot">
        <AiComposer
          :busy="busy"
          :mode="mode"
          :model="model"
          placeholder="Tanya Jakpar AI…"
          @send="c.send"
          @stop="c.stop"
          @mode-change="c.setMode"
        />
      </div>
    </div>
  </div>
</template>
