import type { EventAliran } from "./event-agen";

/**
 * Baca aliran NDJSON Jakpar AI: satu event per baris, baris boleh terpotong di antara chunk (juga di
 * tengah karakter UTF-8). `ping` (penjaga koneksi Cloudflare, tiap 15 detik) dibuang di sini.
 * Sama dengan pembaca di `use-ai.ts` v2.
 */
export async function* bacaNdjson(body: ReadableStream<Uint8Array>): AsyncGenerator<Exclude<EventAliran, { type: "ping" }>> {
  const reader = body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  const urai = (baris: string) => JSON.parse(baris) as EventAliran;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let nl: number;
      while ((nl = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, nl).trim();
        buf = buf.slice(nl + 1);
        if (!line) continue;
        const e = urai(line);
        if (e.type !== "ping") yield e;
      }
    }
    buf += dec.decode();
    if (buf.trim()) {
      const e = urai(buf.trim());
      if (e.type !== "ping") yield e;
    }
  } finally {
    // Konsumen berhenti lebih awal (event `error`): tutup koneksinya juga.
    reader.cancel().catch(() => {});
  }
}
