/**
 * State percakapan Jakpar AI (port `features/ai/use-ai.ts` v2). Satu panggilan `useAi()` = satu
 * percakapan, hidup selama komponen pemanggilnya terpasang (halaman /ai dan dock masing-masing punya
 * sendiri, seperti dua `AiProvider` di v2). Riwayat hanya di memori tab (SPEC Jakpar AI §1).
 *
 * Status model lewat `useApi` (`GET ai/status`). Pertanyaan dikirim dengan `fetch` biasa ke proxy
 * `POST /_api/ai/chat`, karena jawabannya aliran NDJSON yang dibaca bertahap, bukan amplop JSON.
 */
import { onMounted, ref } from "vue";
import { useApi } from "../../shared/composables/useApi";
import type { AiMode, ChartSpec } from "../utils/event-agen";
import { bacaNdjson } from "../utils/ndjson";

/** Satu langkah tool yang dijalankan agen (cari data, query, grafik). */
export type Step = {
  id: string;
  tool: string;
  label: string;
  sql?: string;
  status: "running" | "ok" | "error";
  error?: string;
  columns?: string[];
  rows?: Record<string, unknown>[];
  rowCount?: number;
  tables?: { fq: string; title?: string; rows: number }[];
};

export type Msg = {
  role: "user" | "assistant";
  content: string;
  mode?: AiMode;
  steps?: Step[];
  charts?: ChartSpec[];
  /** Teks status saat agen bekerja. */
  status?: string;
  /** Angka di jawaban yang tidak ditemukan di hasil query. */
  unverified?: string[];
  streaming?: boolean;
  failed?: boolean;
};

export type InfoModel = { model: string; configured: boolean };

/** Galat yang ditampilkan apa adanya di percakapan (tanpa awalan "terjadi kesalahan"), mis. batas 429. */
class GalatRamah extends Error {}

/** Batas laju (throttle Laravel 6/menit · 60/hari, kuota harian Data API): pesan ramah, bukan galat teknis. */
const PESAN_429 = "Batas pertanyaan Jakpar AI tercapai. Coba lagi nanti.";

function newSessionId(): string {
  const r = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : Math.random().toString(36).slice(2);
  return `atlas-${r}`;
}

/** Galat sebelum aliran dimulai: amplop galat portal `{success:false, message, errors:{code}}`. */
async function galatRespons(res: Response): Promise<Error> {
  const j = (await res.json().catch(() => null)) as { message?: string; errors?: { code?: string } } | null;
  if (res.status === 429) return new GalatRamah(j?.message ?? PESAN_429);
  if (j?.errors?.code === "AI_TIDAK_DIKONFIGURASI") return new Error("LLM belum dikonfigurasi di server.");
  return new Error(j?.message ?? `AI gagal merespons (${res.status})`);
}

export function useAi() {
  const api = useApi();
  const messages = ref<Msg[]>([]);
  const busy = ref(false);
  const error = ref<string | null>(null);
  const mode = ref<AiMode>("ask");
  const model = ref<InfoModel | null>(null);
  let abort: AbortController | null = null;
  // Satu ID per percakapan → header x-opencode-session (prompt caching di OpenCode Go).
  let session = newSessionId();

  onMounted(() => {
    api<InfoModel>("ai/status")
      .then(({ data }) => (model.value = { model: data.model, configured: data.configured }))
      .catch(() => {});
  });

  async function send(text: string, modeOverride?: AiMode) {
    const q = text.trim();
    if (!q || busy.value) return;
    const useMode = modeOverride ?? mode.value;
    error.value = null;

    const history: Msg[] = [...messages.value, { role: "user", content: q, mode: useMode }];
    messages.value = [...history, { role: "assistant", content: "", mode: useMode, steps: [], charts: [], streaming: true, status: "Manggil Jakpar AI…" }];
    // Objek reaktif pesan asisten: diubah langsung per event.
    const cur = messages.value[messages.value.length - 1]!;
    busy.value = true;

    const ac = new AbortController();
    abort = ac;
    try {
      const res = await fetch("/_api/ai/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: ac.signal,
        body: JSON.stringify({
          mode: useMode,
          session,
          messages: history.map((m) => ({
            role: m.role,
            content: m.content,
            queries: m.role === "assistant"
              ? [...(m.charts ?? []).map((c) => c.sql), ...(m.steps ?? []).filter((s) => s.tool === "run_sql" && s.status === "ok" && s.sql).map((s) => s.sql!)].slice(0, 4)
              : undefined,
          })),
        }),
      });
      if (!res.ok || !res.body) throw await galatRespons(res);

      let finished = false;
      for await (const e of bacaNdjson(res.body)) {
        switch (e.type) {
          case "status":
            cur.status = e.text;
            break;
          case "step":
            cur.steps!.push({ id: e.id, tool: e.tool, label: e.label, sql: e.sql, status: "running" });
            cur.status = e.label + "…";
            break;
          case "step_done": {
            const i = cur.steps!.findIndex((s) => s.id === e.id);
            if (i >= 0)
              cur.steps![i] = {
                ...cur.steps![i]!,
                status: e.ok ? "ok" : "error",
                error: e.error,
                columns: e.columns,
                rows: e.rows,
                rowCount: e.rowCount,
                tables: e.tables,
              };
            break;
          }
          case "chart":
            cur.charts!.push(e.chart);
            break;
          case "answer":
            cur.content = e.text;
            break;
          case "done":
            cur.unverified = e.unverified;
            cur.streaming = false;
            cur.status = undefined;
            finished = true;
            break;
          case "error":
            throw new Error(e.message);
        }
      }
      if (!finished) throw new Error("Koneksi ke Jakpar AI terputus sebelum jawaban selesai");
    } catch (e) {
      const msg = ac.signal.aborted ? "Dihentikan." : e instanceof Error ? e.message : String(e);
      cur.streaming = false;
      cur.status = undefined;
      cur.failed = !ac.signal.aborted;
      // Penekanan memakai *…*: mini-markdown hanya mengenal bintang (garis bawah tampil mentah).
      if (!cur.content) cur.content = ac.signal.aborted ? "*Dihentikan.*" : e instanceof GalatRamah ? msg : `Maaf, terjadi kesalahan: ${msg}`;
      if (!ac.signal.aborted) error.value = msg;
    } finally {
      abort = null;
      busy.value = false;
    }
  }

  const stop = () => abort?.abort();

  function newChat() {
    abort?.abort();
    session = newSessionId();
    messages.value = [];
    error.value = null;
  }

  const setMode = (m: AiMode) => (mode.value = m);

  return { messages, busy, error, send, stop, newChat, mode, setMode, model };
}
