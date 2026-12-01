// Paritas Jakpar AI (SPEC Jakpar AI §6): portal vs dispar.rantai.dev. Jawaban LLM tidak
// deterministik, jadi endpoint AI di KEDUA sisi dicegat dan dibalas rekaman yang sama dari fixture
// server repo service (`fixtures/data-api/`: status model + satu percakapan NDJSON nyata). LLM tidak
// pernah dipanggil: produksi `GET/POST /api/ai/chat`, portal `GET /_api/ai/status` + `POST /_api/ai/chat`.
import { readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type Page } from "@playwright/test";
import { bandingkanHalaman, type OpsiParitas } from "./bantu";

const FIXTURE = join(
  resolve(fileURLToPath(new URL("../..", import.meta.url)), process.env.SERVICE_REPO ?? "../service-data-statistik"),
  "fixtures",
  "data-api",
);
const rekaman = (awalan: string) => {
  const berkas = readdirSync(FIXTURE).find((f) => f.startsWith(awalan));
  if (!berkas) throw new Error(`rekaman ${awalan}* tidak ada di ${FIXTURE}`);
  return JSON.parse(readFileSync(join(FIXTURE, berkas), "utf8")) as { body: string };
};
const STATUS = JSON.parse(rekaman("v1_ai_status.").body).data as { model: string; configured: boolean; mode: string };
const NDJSON = rekaman("POST_v1_ai_chat.").body;

/** Cegat endpoint AI di kedua sisi dengan rekaman yang sama (bentuk respons sesuai sisi masing-masing). */
const cegatAi = async (page: Page, produksi: boolean) => {
  const ndjson = { status: 200, contentType: "application/x-ndjson; charset=utf-8", body: NDJSON };
  if (produksi) {
    await page.route("**/api/ai/chat", (r) =>
      r.request().method() === "POST" ? r.fulfill(ndjson) : r.fulfill({ json: { model: STATUS.model, configured: STATUS.configured } }),
    );
  } else {
    await page.route("**/_api/ai/status", (r) => r.fulfill({ json: { success: true, message: "OK", data: STATUS, meta: { request_id: "paritas" } } }));
    await page.route("**/_api/ai/chat", (r) => r.fulfill(ndjson));
  }
};

const AI: OpsiParitas = { rute: cegatAi, tunggu: ".ai-topbar .crumb:has-text('·')" };

test("AI-P01 /ai keadaan kosong", async ({ browser, page }, info) => {
  await bandingkanHalaman(browser, page, "/ai", info, AI);
});

test("AI-P02 /ai render rekaman (langkah, grafik, jawaban)", async ({ browser, page }, info) => {
  await bandingkanHalaman(browser, page, "/ai", info, {
    ...AI,
    siapkan: async (p) => {
      const kotak = p.getByLabel("Pesan untuk Jakpar AI");
      await kotak.fill("Berapa kunjungan wisman ke Jakarta per tahun?");
      await kotak.press("Enter");
      await p.locator(".msg-bot .prose .md-p").first().waitFor();
      await expect(p.locator(".think-body")).toHaveCount(0);
      // Gulir halus (scrollIntoView) selesai di kedua sisi sebelum tangkapan.
      await p.waitForTimeout(800);
    },
  });
});

// Dock dibandingkan di halaman 404: isinya statis dan sama di kedua sisi (tidak bergantung data),
// sehingga beda yang muncul hanya dari header dan dock.
const DOCK = "/paritas-jakpar-ai-tidak-ada";

test("AI-P03 dock tertutup", async ({ browser, page }, info) => {
  await bandingkanHalaman(browser, page, DOCK, info, { rute: cegatAi, tunggu: ".ai-dock-btn" });
});

test("AI-P04 dock terbuka", async ({ browser, page }, info) => {
  await bandingkanHalaman(browser, page, DOCK, info, {
    rute: cegatAi,
    tunggu: ".ai-dock-btn",
    siapkan: async (p) => {
      await p.locator(".ai-dock-btn").click();
      await p.locator(".ai-dock-panel .composer-hint").getByText(STATUS.model).waitFor();
    },
  });
});
