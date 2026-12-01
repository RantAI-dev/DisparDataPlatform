/**
 * Proxy browser → Laravel (SPEC §5.2): `/_api/**` diteruskan ke `/api/v1/**`.
 *
 * - Hanya GET/HEAD; selain itu 405. Satu pengecualian: `POST ai/chat` (Jakpar AI) dengan body
 *   ≤ 64 KB, yang diteruskan bersama `content-type`; responsnya NDJSON dialirkan per baris.
 * - Token frontend disisipkan di server dan tidak pernah dikirim ke browser.
 * - `sistem/*` ditolak 404 (rute admin/kesehatan tidak dibuka lewat browser).
 * - X-Forwarded-For (+ IP pemanggil) dan X-Request-Id diteruskan.
 * - Hanya header respons dalam daftar izin yang dikembalikan; body dialirkan (ekspor besar).
 */
import { randomUUID } from "node:crypto";
import type { H3Event } from "h3";

const HEADER_KELUAR = ["content-type", "content-disposition", "cache-control", "x-request-id", "retry-after", "x-row-count"];

// Batas tunggu Laravel: di atas timeout ekspor Data API (300 s, SPEC §4.6) supaya aliran ekspor
// tidak terpotong, tetapi request yang macet tetap berakhir.
const BATAS_MS = 330_000;

/** Satu-satunya rute yang menerima POST (SPEC Jakpar AI §5), dan batas body-nya. */
const RUTE_POST = "ai/chat";
const BATAS_BODY = 64 * 1024;

function gagal(event: H3Event, status: number, code: string, message: string) {
  setResponseStatus(event, status);
  setResponseHeader(event, "content-type", "application/json");
  return { success: false, message, errors: { code }, meta: { request_id: null } };
}

/**
 * Body request dengan batas byte, juga untuk body tanpa Content-Length (chunked). Melebihi batas →
 * `null`; sisa body tidak dibaca dan koneksi ditutup setelah respons 413.
 */
function bacaBody(event: H3Event): Promise<Buffer | null> {
  const req = event.node.req;
  if (Number(req.headers["content-length"] ?? 0) > BATAS_BODY) return Promise.resolve(null);
  return new Promise((resolve, reject) => {
    const potongan: Buffer[] = [];
    let ukuran = 0;
    const selesai = (hasil: Buffer | null) => {
      req.off("data", data).off("end", akhir).off("error", reject);
      resolve(hasil);
    };
    const data = (c: Buffer) => {
      ukuran += c.length;
      if (ukuran > BATAS_BODY) {
        req.pause();
        selesai(null);
      } else potongan.push(c);
    };
    const akhir = () => selesai(Buffer.concat(potongan));
    req.on("data", data).on("end", akhir).on("error", reject);
  });
}

export default defineEventHandler(async (event) => {
  const { laravelUrl, frontendToken } = useRuntimeConfig(event);
  const masuk = getRequestURL(event);
  const sisa = masuk.pathname.replace(/^\/_api\/?/, "");

  const postAi = event.method === "POST" && sisa === RUTE_POST;
  if (event.method !== "GET" && event.method !== "HEAD" && !postAi) {
    setResponseHeader(event, "allow", sisa === RUTE_POST ? "GET, HEAD, POST" : "GET, HEAD");
    return gagal(event, 405, "METHOD_NOT_ALLOWED", "Metode tidak diizinkan.");
  }

  // Periksa segmen SETELAH di-decode (Laravel juga men-decode): tolak `.`/`..`, garis miring
  // tersembunyi (`..%2f`), segmen kosong (`//sistem` akan lolos dari cek segmen pertama), dan
  // sistem/* termasuk bentuk ter-encode (`%73istem`).
  let segmen: string[];
  try {
    segmen = sisa.split("/").map((s) => decodeURIComponent(s));
  } catch {
    return gagal(event, 404, "NOT_FOUND", "Alamat tidak ditemukan.");
  }
  // Satu garis miring di akhir (`katalog/`) tetap boleh, seperti sebelumnya.
  const berbahaya = segmen.some((d, i) => (d === "" && i < segmen.length - 1) || d === "." || d === ".." || /[/\\]/.test(d));
  const tujuan = new URL(`/api/v1/${sisa}${masuk.search}`, laravelUrl);
  if (berbahaya || segmen[0]?.toLowerCase() === "sistem" || !tujuan.pathname.startsWith("/api/v1/")) {
    return gagal(event, 404, "NOT_FOUND", "Alamat tidak ditemukan.");
  }

  let body: Uint8Array<ArrayBuffer> | undefined;
  if (postAi) {
    const isi = await bacaBody(event);
    if (!isi) {
      setResponseHeader(event, "connection", "close");
      return gagal(event, 413, "PAYLOAD_TOO_LARGE", "Pertanyaan terlalu panjang.");
    }
    body = new Uint8Array(isi);
  }

  // Klien yang berhenti (tombol Stop Jakpar AI) memutus request ke Laravel, supaya Data API ikut
  // membatalkan panggilan LLM-nya.
  const putus = new AbortController();
  if (postAi) event.node.res.once("close", () => putus.abort());

  const xff = getRequestHeader(event, "x-forwarded-for");
  const ip = event.node.req.socket.remoteAddress;
  let habisWaktu = false;
  const res = await fetch(tujuan, {
    method: event.method,
    signal: AbortSignal.any([AbortSignal.timeout(BATAS_MS), putus.signal]),
    body,
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${frontendToken}`,
      "X-Forwarded-For": [xff, ip].filter(Boolean).join(", "),
      "X-Request-Id": getRequestHeader(event, "x-request-id") ?? randomUUID(),
      ...(postAi ? { "Content-Type": getRequestHeader(event, "content-type") ?? "application/json" } : {}),
    },
  }).catch((e: unknown) => {
    habisWaktu = e instanceof DOMException && e.name === "TimeoutError";
    return null;
  });

  if (!res) {
    return habisWaktu
      ? gagal(event, 504, "GATEWAY_TIMEOUT", "Server portal terlalu lama menjawab.")
      : gagal(event, 503, "UPSTREAM_UNAVAILABLE", "Server portal sedang tidak tersedia.");
  }

  setResponseStatus(event, res.status);
  for (const h of HEADER_KELUAR) {
    const v = res.headers.get(h);
    if (v !== null) setResponseHeader(event, h, v);
  }
  if (!res.body) return null;
  if (!postAi) return sendStream(event, res.body);
  // Reverse proxy di depan Nuxt tidak boleh menampung aliran jawaban. Aliran yang terputus (klien
  // berhenti atau Laravel mati di tengah jalan) cukup diakhiri; browser membaca event `done` yang hilang.
  setResponseHeader(event, "x-accel-buffering", "no");
  return sendStream(event, res.body).catch(() => event.node.res.end());
});
