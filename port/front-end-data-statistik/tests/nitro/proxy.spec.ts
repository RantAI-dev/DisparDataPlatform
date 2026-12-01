// Proxy /_api (SPEC §5.2) dan halaman error, dijalankan pada build Nuxt sungguhan dengan Laravel palsu.
import { createServer, type IncomingMessage } from "node:http";
import type { AddressInfo } from "node:net";
import { fileURLToPath } from "node:url";
import { afterAll, describe, expect, it } from "vitest";
import { $fetch, fetch, setup } from "@nuxt/test-utils/e2e";

const TOKEN = "token-frontend-rahasia-uji";
const diterima: IncomingMessage[] = [];
/** Body POST yang sampai ke Laravel palsu, berurutan. */
const bodyDiterima: string[] = [];
/** Dipanggil uji stream untuk melepas baris kedua NDJSON. */
let lepasBarisKedua: () => void = () => {};
/** Terisi saat koneksi Laravel ditutup sebelum respons selesai (klien proxy berhenti). */
let laravelDiputus = false;

const laravel = createServer((req, res) => {
  diterima.push(req);
  if (req.method === "POST") {
    // Laravel palsu untuk POST /api/v1/ai/chat: baris pertama langsung, baris kedua menunggu uji.
    let isi = "";
    req.setEncoding("utf8");
    req.on("data", (c: string) => (isi += c));
    req.on("end", () => {
      bodyDiterima.push(isi);
      res.writeHead(200, { "content-type": "application/x-ndjson; charset=utf-8", "cache-control": "no-store" });
      res.write('{"type":"status","text":"Memulai"}\n');
      res.on("close", () => (laravelDiputus = !res.writableFinished));
      new Promise<void>((r) => (lepasBarisKedua = r)).then(() => {
        if (!res.destroyed) res.end('{"type":"done","unverified":[],"steps":0,"ms":1}\n');
      });
    });
    return;
  }
  // Laravel "nakal": memantulkan Authorization di header. Proxy tidak boleh meneruskannya.
  res.writeHead(200, {
    "content-type": "application/json",
    "x-request-id": String(req.headers["x-request-id"] ?? ""),
    "x-pantul-auth": String(req.headers.authorization ?? ""),
    "set-cookie": "sesi=x",
  });
  res.end(JSON.stringify({ success: true, message: "OK", data: { path: req.url }, meta: { request_id: "r" } }));
});
await new Promise<void>((r) => laravel.listen(0, "127.0.0.1", r));
afterAll(() => laravel.close());

await setup({
  rootDir: fileURLToPath(new URL("../..", import.meta.url)),
  server: true,
  browser: false,
  env: {
    NUXT_LARAVEL_URL: `http://127.0.0.1:${(laravel.address() as AddressInfo).port}`,
    NUXT_FRONTEND_TOKEN: TOKEN,
  },
});

describe("proxy /_api", () => {
  it("meneruskan GET ke /api/v1 dengan token, f[] berulang, XFF, dan X-Request-Id", async () => {
    const res = await fetch("/_api/dataset/x/baris?f[]=a&f[]=b&page=2", {
      headers: { "x-request-id": "rid-uji-123", "x-forwarded-for": "203.0.113.9" },
    });
    expect(res.status).toBe(200);
    const req = diterima.at(-1)!;
    expect(req.url).toBe("/api/v1/dataset/x/baris?f[]=a&f[]=b&page=2");
    expect(req.headers.authorization).toBe(`Bearer ${TOKEN}`);
    expect(req.headers["x-request-id"]).toBe("rid-uji-123");
    expect(String(req.headers["x-forwarded-for"])).toMatch(/^203\.0\.113\.9, /);
    expect(res.headers.get("x-request-id")).toBe("rid-uji-123");
  });

  it("tidak pernah mengembalikan token ke browser", async () => {
    const res = await fetch("/_api/katalog");
    const semuaHeader = [...res.headers.entries()].map(([k, v]) => `${k}: ${v}`).join("\n");
    expect(semuaHeader).not.toContain(TOKEN);
    expect(res.headers.get("x-pantul-auth")).toBeNull();
    expect(res.headers.get("set-cookie")).toBeNull();
    expect(await res.text()).not.toContain(TOKEN);
  });

  it("menolak selain GET (405)", async () => {
    for (const method of ["POST", "PUT", "PATCH", "DELETE"]) {
      const res = await fetch("/_api/katalog", { method });
      expect(res.status).toBe(405);
    }
  });

  it("POST hanya untuk ai/chat persis: rute lain dan metode lain di ai/chat tetap 405", async () => {
    const sebelum = diterima.length;
    for (const alamat of ["/_api/ai/status", "/_api/ai/chat/", "/_api/ai/chat/x", "/_api/ai%2Fchat", "/_api/AI/chat", "/_api/x/ai/chat"]) {
      expect((await fetch(alamat, { method: "POST", body: "{}" })).status, alamat).toBe(405);
    }
    for (const method of ["PUT", "PATCH", "DELETE"]) {
      expect((await fetch("/_api/ai/chat", { method, body: "{}" })).status).toBe(405);
    }
    expect(diterima.length).toBe(sebelum);
  });

  it("POST ai/chat: body + content-type + token diteruskan, NDJSON dialirkan per baris tanpa buffer", async () => {
    const body = JSON.stringify({ mode: "ask", messages: [{ role: "user", content: "Berapa wisman 2025?" }], session: "atlas-uji" });
    const res = await fetch("/_api/ai/chat", {
      method: "POST",
      headers: { "content-type": "application/json", "x-forwarded-for": "203.0.113.7" },
      body,
    });
    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toContain("application/x-ndjson");
    expect(res.headers.get("x-accel-buffering")).toBe("no");
    const req = diterima.at(-1)!;
    expect(req.method).toBe("POST");
    expect(req.url).toBe("/api/v1/ai/chat");
    expect(req.headers.authorization).toBe(`Bearer ${TOKEN}`);
    expect(req.headers["content-type"]).toBe("application/json");
    expect(String(req.headers["x-forwarded-for"])).toMatch(/^203\.0\.113\.7, /);
    expect(bodyDiterima.at(-1)).toBe(body);

    // Baris pertama harus sampai sementara Laravel masih menahan baris kedua.
    const reader = res.body!.getReader();
    const dec = new TextDecoder();
    const pertama = await reader.read();
    expect(dec.decode(pertama.value)).toBe('{"type":"status","text":"Memulai"}\n');
    lepasBarisKedua();
    let sisa = "";
    for (let r = await reader.read(); !r.done; r = await reader.read()) sisa += dec.decode(r.value, { stream: true });
    expect(sisa).toBe('{"type":"done","unverified":[],"steps":0,"ms":1}\n');
  });

  it("POST ai/chat: klien berhenti → koneksi ke Laravel ikut diputus", async () => {
    laravelDiputus = false;
    const ac = new AbortController();
    const res = await fetch("/_api/ai/chat", { method: "POST", headers: { "content-type": "application/json" }, body: "{}", signal: ac.signal });
    const reader = res.body!.getReader();
    await reader.read();
    ac.abort();
    await expect.poll(() => laravelDiputus, { timeout: 5_000 }).toBe(true);
    lepasBarisKedua();
  });

  it("POST ai/chat: body > 64 KB → 413 tanpa meneruskan, juga tanpa Content-Length (chunked)", async () => {
    const sebelum = diterima.length;
    const besar = "x".repeat(64 * 1024 + 1);
    const res = await fetch("/_api/ai/chat", { method: "POST", headers: { "content-type": "application/json" }, body: besar });
    expect(res.status).toBe(413);
    expect((await res.json()).errors.code).toBe("PAYLOAD_TOO_LARGE");

    const potongan = new TextEncoder().encode("y".repeat(16 * 1024));
    let n = 0;
    const aliran = new ReadableStream<Uint8Array>({
      pull(c) {
        if (n++ < 6) c.enqueue(potongan);
        else c.close();
      },
    });
    const chunked = await fetch("/_api/ai/chat", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: aliran,
      duplex: "half",
    } as RequestInit);
    expect(chunked.status).toBe(413);
    expect(diterima.length).toBe(sebelum);

    // Tepat 64 KB masih diterima.
    const pas = await fetch("/_api/ai/chat", { method: "POST", headers: { "content-type": "application/json" }, body: "z".repeat(64 * 1024) });
    expect(pas.status).toBe(200);
    lepasBarisKedua();
    await pas.text();
    expect(bodyDiterima.at(-1)).toHaveLength(64 * 1024);
  });

  it("menolak sistem/* (404) tanpa meneruskan ke Laravel", async () => {
    const sebelum = diterima.length;
    for (const alamat of ["/_api/sistem/kesehatan", "/_api/sistem/log", "/_api/SISTEM/job", "/_api/%73istem/kesehatan", "/_api/sistem%2Flog", "/_api//sistem/kesehatan", "/_api//sistem/log", "/_api/katalog//x", "/_api///sistem/job/"]) {
      expect((await fetch(alamat)).status).toBe(404);
    }
    expect(diterima.length).toBe(sebelum);
  });

  it("menolak jalur yang keluar dari /api/v1 (../)", async () => {
    const sebelum = diterima.length;
    // Sampai ke proxy (encoded slash/backslash, UTF-8 rusak) → 404 oleh proxy.
    for (const alamat of ["/_api/..%2f..%2fsanctum/csrf-cookie", "/_api/katalog/..%5c..%5cx", "/_api/%E0%A4%A"]) {
      expect((await fetch(alamat)).status).toBe(404);
    }
    // %2e%2e sudah dinormalkan klien HTTP menjadi /docs/api (bukan /_api): tidak sampai ke proxy.
    await fetch("/_api/%2e%2e/%2e%2e/docs/api");
    expect(diterima.length).toBe(sebelum);
  });
});

describe("halaman", () => {
  it("redirect lama memakai 307 seperti produksi", async () => {
    const res = await fetch("/atlas/golf", { redirect: "manual" });
    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toBe("/gpci/lapangan-golf");
  });

  it("key section tak dikenal → halaman 404 bergaya Next.js", async () => {
    // Browser meminta HTML; tanpa Accept html Nitro menjawab JSON.
    const res = await fetch("/atlas/tidak-ada", { headers: { accept: "text/html" } });
    expect(res.status).toBe(404);
    const html = await res.text();
    expect(html).toContain("404: This page could not be found.");
    expect(html).toContain('<meta name="robots" content="noindex">');
    expect(html).toContain("next-error-h1");
  });

  it("head sama dengan platform-v2", async () => {
    // /docs dirender dari OpenAPI yang di-bundle (tanpa panggilan Laravel), jadi aman untuk Laravel palsu.
    const html = await $fetch<string>("/docs");
    expect(html).toMatch(/<html\s+lang="id"/);
    expect(html).toContain('<link rel="manifest" href="/site.webmanifest">');
  });
});
