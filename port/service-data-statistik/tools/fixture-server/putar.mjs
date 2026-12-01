#!/usr/bin/env node
// Pemutar fixture Data API (plan 10). Melayani rekaman di fixtures/data-api/ sebagai pengganti
// Data API untuk CI dan e2e. URL yang tidak terekam dijawab 599 supaya kekurangan rekaman
// langsung terlihat, bukan tertutup data palsu.
//
// Rekaman POST (`"metode": "POST"`, mis. /v1/ai/chat) diputar tanpa melihat isi body. Rekaman
// NDJSON dialirkan per baris dengan jeda kecil supaya e2e melihat aliran bertahap.
//
//   node tools/fixture-server/putar.mjs            # port 8080, direktori fixtures/data-api
//   PORT=18080 FIXTURE_DIR=… node tools/fixture-server/putar.mjs
import { createServer } from "node:http";
import { readdirSync, readFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { normalkan, kunciRekaman } from "./kunci.mjs";

const AKAR = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const JEDA_NDJSON_MS = 50;

export function muatRekaman(dir) {
  const rekaman = new Map();
  for (const berkas of readdirSync(dir).filter((f) => f.endsWith(".json")).sort()) {
    const r = JSON.parse(readFileSync(join(dir, berkas), "utf8"));
    rekaman.set(kunciRekaman(r.metode, r.kunci), r);
  }
  return rekaman;
}

function json(res, status, isi) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(isi));
}

export function buatServer(rekaman) {
  // Sakelar uji "Data API mati" (e2e sistem, plan 16): POST /__uji/mati | /__uji/hidup. Selama mati,
  // setiap GET diputus tanpa jawaban, seperti Data API yang tidak bisa dihubungi.
  let mati = false;
  return createServer((req, res) => {
    if (req.method === "POST" && (req.url === "/__uji/mati" || req.url === "/__uji/hidup")) {
      mati = req.url === "/__uji/mati";
      return json(res, 200, { mati });
    }
    if (mati) {
      return req.socket.destroy();
    }
    const kunci = normalkan(req.url ?? "/");
    const pos = req.method === "POST" ? rekaman.get(kunciRekaman("POST", kunci)) : undefined;
    if (req.method !== "GET" && req.method !== "HEAD" && !pos) {
      return json(res, 405, { error: { code: "METHOD_NOT_ALLOWED", message: "Pemutar fixture hanya melayani GET dan POST yang terekam." } });
    }
    // Rute AI meniru Data API: tanpa token Bearer dijawab 401.
    if (kunci.startsWith("/v1/ai/") && !/^Bearer \S+/.test(req.headers.authorization ?? "")) {
      return json(res, 401, { error: { code: "UNAUTHORIZED", message: "Token Bearer wajib.", detail: null } });
    }
    const r = pos ?? rekaman.get(kunci);
    if (!r) {
      return json(res, 599, {
        error: {
          code: "FIXTURE_TIDAK_ADA",
          message: "URL ini belum direkam. Tambahkan ke tools/fixture-server/daftar-url.txt lalu jalankan rekam.mjs.",
          detail: { kunci },
        },
      });
    }
    const requestId = req.headers["x-request-id"];
    res.writeHead(r.status, {
      "content-type": "application/json",
      ...r.headers,
      ...(requestId ? { "x-request-id": requestId } : {}),
    });
    if (req.method !== "HEAD" && (r.headers?.["content-type"] ?? "").includes("ndjson")) {
      return alirkanBaris(req, res, r.body);
    }
    res.end(req.method === "HEAD" ? undefined : r.body);
  });
}

async function alirkanBaris(req, res, body) {
  req.resume(); // isi body POST tidak dipakai
  for (const baris of body.split(/(?<=\n)/)) {
    if (res.destroyed) return;
    res.write(baris);
    await new Promise((r) => setTimeout(r, JEDA_NDJSON_MS));
  }
  res.end();
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const dir = process.env.FIXTURE_DIR ?? join(AKAR, "fixtures", "data-api");
  const port = Number(process.env.PORT ?? 8080);
  const rekaman = muatRekaman(dir);
  buatServer(rekaman).listen(port, () => {
    console.log(`pemutar fixture: ${rekaman.size} rekaman dari ${dir}, port ${port}`);
  });
}
