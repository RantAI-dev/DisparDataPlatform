<script setup lang="ts">
/** Halaman penuh Jakpar AI (app/ai/page.tsx + features/ai/ai-page.tsx v2), dengan saran pertanyaan per mode. */
import { CalendarDays, Database, Hotel, LayoutDashboard, Map as MapIcon, Plane, Plus, TrendingUp, Utensils } from "lucide-vue-next";
import { useAi } from "../composables/useAi";
import type { AiMode } from "../utils/event-agen";

const SUGGESTIONS: Record<AiMode, { icon: typeof Plane; label: string }[]> = {
  ask: [
    { icon: Plane, label: "Berapa total kunjungan wisman ke Jakarta tahun 2025, dan 5 negara asal terbesar?" },
    { icon: TrendingUp, label: "Tren kunjungan wisman per bulan 2024–2026 (grafik garis)" },
    { icon: Hotel, label: "Tingkat hunian kamar hotel berbintang di Jakarta dari tahun ke tahun" },
    { icon: MapIcon, label: "Destinasi wisata (DTW) dengan pengunjung terbanyak" },
    { icon: Utensils, label: "Jumlah usaha kuliner per wilayah kota" },
    { icon: Database, label: "Data apa saja yang tersedia tentang event dan pertunjukan?" },
  ],
  bi: [
    { icon: LayoutDashboard, label: "Dashboard wisatawan mancanegara: total, tren bulanan, negara asal, pintu masuk" },
    { icon: Hotel, label: "Analisis akomodasi: jumlah hotel, kamar, dan tingkat hunian" },
    { icon: CalendarDays, label: "Analisis event pariwisata Jakarta per tahun dan kategori" },
    { icon: MapIcon, label: "Analisis kunjungan ke 31 daya tarik wisata (wisnus vs wisman)" },
  ],
};

const c = useAi();
const { messages, busy, error, mode, model } = c;
</script>

<template>
  <div class="ai-shell">
    <div class="ai-app">
      <div class="ai-topbar">
        <h1>Jakpar AI</h1>
        <span class="crumb">
          <span class="chan-dot" />
          Dispar Lakehouse{{ model?.configured ? ` · ${model.model}` : "" }}
        </span>
        <div class="ai-topbar-spacer" />
        <span class="pill">
          <span class="chan-dot" :style="{ background: mode === 'bi' ? 'var(--accent-purple)' : 'var(--accent-green)' }" />
          {{ mode === "bi" ? "BI mode" : "Ask mode" }} · read-only
        </span>
        <button class="icon-btn" title="Mulai percakapan baru" @click="c.newChat">
          <Plus />
        </button>
      </div>

      <div class="scroll-area">
        <div v-if="messages.length === 0" class="chat-empty">
          <div class="ce-mark mascot">
            <AiJekateAvatar :size="96" />
          </div>
          <div>
            <h2>Halo, aye Jakpar AI!</h2>
            <p>
              {{
                mode === "bi"
                  ? "Mode BI: sebut aja topiknya, aye susunin dashboard — KPI, beberapa grafik, dan insight."
                  : "Tanya apa aja soal data pariwisata & ekraf Jakarta — aye cariin tabelnya, jalanin query, terus bikin grafiknya."
              }}
            </p>
            <p v-if="model && !model.configured" style="color: var(--destructive)">LLM belum dikonfigurasi di server (LLM_KEY kosong).</p>
          </div>
          <div class="ce-grid">
            <button v-for="s in SUGGESTIONS[mode]" :key="s.label" :disabled="busy" class="ce-chip" @click="c.send(s.label)">
              <component :is="s.icon" class="size-3.5 text-[color:var(--brand-sky)]" />
              <span>{{ s.label }}</span>
            </button>
          </div>
        </div>
        <AiMessages v-else :messages="messages" :busy="busy" :error="error" />
      </div>

      <AiComposer
        :busy="busy"
        :mode="mode"
        :model="model"
        @send="c.send"
        @stop="c.stop"
        @mode-change="c.setMode"
      />
    </div>
  </div>
</template>
