// node --test tools/fixture-server/
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { normalkan, namaBerkas, kunciRekaman } from "./kunci.mjs";
import { muatRekaman, buatServer } from "./putar.mjs";

test("kunci tidak bergantung urutan parameter, parameter kosong, atau gaya encoding spasi", () => {
  const k = normalkan("/v1/x?b=2&a=Jakarta%20Barat&c=");
  assert.equal(k, "/v1/x?a=Jakarta%20Barat&b=2");
  assert.equal(normalkan("/v1/x/?a=Jakarta+Barat&b=2"), k);
});

test("kunci mempertahankan urutan nilai parameter berulang (f=)", () => {
  assert.equal(normalkan("/v1/d?sort=a:asc&f=n:in:B&f=n:in:A"), "/v1/d?f=n%3Ain%3AB&f=n%3Ain%3AA&sort=a%3Aasc");
});

test("nama berkas unik per query dan aman untuk sistem berkas", () => {
  const a = namaBerkas("/v1/dataset/x/baris?size=5");
  const b = namaBerkas("/v1/dataset/x/baris?size=6");
  assert.match(a, /^v1_dataset_x_baris\.[0-9a-f]{10}\.json$/);
  assert.notEqual(a, b);
});

async function denganServer(rekaman, fn) {
  const dir = mkdtempSync(join(tmpdir(), "fixture-"));
  for (const r of rekaman) writeFileSync(join(dir, namaBerkas(kunciRekaman(r.metode, r.kunci))), JSON.stringify(r));
  const server = buatServer(muatRekaman(dir)).listen(0);
  await new Promise((r) => server.once("listening", r));
  try {
    await fn(`http://127.0.0.1:${server.address().port}`);
  } finally {
    server.close();
  }
}

test("pemutar mengirim body mentah, status, dan memantulkan X-Request-Id", async () => {
  const body = '{"data":{"id":18446744073709551615,"kosong":{}},"meta":{}}';
  await denganServer([{ kunci: "/v1/x?a=1&b=2", status: 200, headers: { "content-type": "application/json" }, body }], async (url) => {
    const res = await fetch(`${url}/v1/x?b=2&a=1`, { headers: { "X-Request-Id": "rid-123" } });
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("x-request-id"), "rid-123");
    assert.equal(await res.text(), body);
  });
});

test("pemutar meneruskan status error yang terekam", async () => {
  await denganServer(
    [{ kunci: "/v1/dataset/tidak-ada", status: 404, headers: { "content-type": "application/json" }, body: '{"error":{"code":"NOT_FOUND"}}' }],
    async (url) => assert.equal((await fetch(`${url}/v1/dataset/tidak-ada`)).status, 404),
  );
});

test("URL yang belum direkam dijawab 599 dengan kuncinya", async () => {
  await denganServer([], async (url) => {
    const res = await fetch(`${url}/v1/belum?z=1`);
    assert.equal(res.status, 599);
    assert.equal((await res.json()).error.detail.kunci, "/v1/belum?z=1");
  });
});

test("selain GET/HEAD ditolak 405", async () => {
  await denganServer([], async (url) => assert.equal((await fetch(`${url}/v1/x`, { method: "POST" })).status, 405));
});

test("pemutar mengirim ulang header terekam (mis. Content-Disposition ekspor)", async () => {
  const headers = { "content-type": "text/csv; charset=utf-8", "content-disposition": 'attachment; filename="x.csv"' };
  await denganServer([{ kunci: "/v1/dataset/x/ekspor?format=csv", status: 200, headers, body: "a,b\n1,2\n" }], async (url) => {
    const res = await fetch(`${url}/v1/dataset/x/ekspor?format=csv`);
    assert.equal(res.headers.get("content-disposition"), 'attachment; filename="x.csv"');
    assert.equal(res.headers.get("content-type"), "text/csv; charset=utf-8");
    assert.equal(await res.text(), "a,b\n1,2\n");
  });
});

test("sakelar uji: /__uji/mati memutus koneksi GET, /__uji/hidup memulihkannya", async () => {
  await denganServer([{ kunci: "/v1/x", status: 200, headers: {}, body: "{}" }], async (url) => {
    assert.deepEqual(await (await fetch(`${url}/__uji/mati`, { method: "POST" })).json(), { mati: true });
    await assert.rejects(fetch(`${url}/v1/x`));
    assert.deepEqual(await (await fetch(`${url}/__uji/hidup`, { method: "POST" })).json(), { mati: false });
    assert.equal((await fetch(`${url}/v1/x`)).status, 200);
  });
});

const NDJSON = '{"type":"status","text":"a"}\n{"type":"step","id":"s1","tool":"run_sql","label":"q"}\n{"type":"done","unverified":[],"steps":1,"ms":5}\n';
const REKAMAN_AI = [
  { kunci: "/v1/ai/chat", metode: "POST", status: 200, headers: { "content-type": "application/x-ndjson" }, body: NDJSON },
  { kunci: "/v1/ai/status", status: 200, headers: { "content-type": "application/json" }, body: '{"data":{"configured":true}}' },
];
const BEARER = { Authorization: "Bearer token-fixture" };

test("POST /v1/ai/chat mengalirkan NDJSON terekam per baris, bertahap, tanpa melihat body", async () => {
  await denganServer(REKAMAN_AI, async (url) => {
    const res = await fetch(`${url}/v1/ai/chat`, { method: "POST", headers: BEARER, body: '{"apa":"saja"}' });
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("content-type"), "application/x-ndjson");
    const potongan = [];
    const pembaca = res.body.getReader();
    for (;;) {
      const { done, value } = await pembaca.read();
      if (done) break;
      potongan.push({ t: Date.now(), teks: new TextDecoder().decode(value) });
    }
    assert.equal(potongan.map((p) => p.teks).join(""), NDJSON);
    assert.ok(potongan.length >= 3, `baris tiba terpisah, bukan sekaligus (${potongan.length} potongan)`);
    assert.ok(potongan.at(-1).t - potongan[0].t >= 80, "ada jeda antarbaris");
  });
});

test("rute AI tanpa token Bearer dijawab 401", async () => {
  await denganServer(REKAMAN_AI, async (url) => {
    assert.equal((await fetch(`${url}/v1/ai/chat`, { method: "POST", body: "{}" })).status, 401);
    const res = await fetch(`${url}/v1/ai/status`);
    assert.equal(res.status, 401);
    assert.equal((await res.json()).error.code, "UNAUTHORIZED");
  });
});

test("GET /v1/ai/status diputar seperti rekaman GET lain; POST rute lain tetap 405", async () => {
  await denganServer(REKAMAN_AI, async (url) => {
    const res = await fetch(`${url}/v1/ai/status`, { headers: BEARER });
    assert.equal(res.status, 200);
    assert.deepEqual(await res.json(), { data: { configured: true } });
    assert.equal((await fetch(`${url}/v1/ai/status`, { method: "POST", headers: BEARER })).status, 405);
  });
});

test("rekaman AI di fixtures/data-api lengkap: langkah, tabel, grafik, jawaban, tanpa ping", () => {
  const rekaman = muatRekaman(join(dirname(fileURLToPath(import.meta.url)), "..", "..", "fixtures", "data-api"));
  const chat = rekaman.get("POST /v1/ai/chat");
  assert.equal(chat.headers["content-type"], "application/x-ndjson");
  const event = chat.body.trim().split("\n").map((b) => JSON.parse(b));
  const tipe = new Set(event.map((e) => e.type));
  for (const t of ["step", "chart", "answer", "done"]) assert.ok(tipe.has(t), `ada event ${t}`);
  assert.ok(!tipe.has("ping"));
  assert.ok(event.some((e) => e.type === "step_done" && e.rows?.length > 0), "step_done berisi rows");
  assert.equal(event.at(-1).type, "done");
  const status = JSON.parse(rekaman.get("/v1/ai/status").body);
  assert.deepEqual(status.data, { model: "deepseek-v4.1-flash", configured: true, mode: "dataapi" });
});
