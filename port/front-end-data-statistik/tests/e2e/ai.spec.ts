// E2E Jakpar AI (SPEC Jakpar AI §7): Nuxt → Laravel → fixture-server yang memutar rekaman NDJSON
// nyata (POST /v1/ai/chat, satu baris per 50 ms) dan status model. Pertanyaan apa pun mendapat
// rekaman yang sama: wisman per tahun (langkah, tabel hasil query, grafik bar, jawaban).
import { expect, test, type Page } from "@playwright/test";

const JUDUL_GRAFIK = "Jumlah Kunjungan Wisman ke Jakarta per Tahun";

// Teks yang diketik sebelum Vue selesai hidrasi ditimpa kosong (terasa di `nuxt dev`), dan tombol
// Kirim baru aktif setelah v-model hidup. Isi ulang sampai Kirim aktif, baru kirim sekali.
async function tanya(page: Page, teks: string) {
  const kotak = page.getByLabel("Pesan untuk Jakpar AI");
  const kirim = page.getByRole("button", { name: "Kirim" });
  await expect(async () => {
    await kotak.fill(teks);
    await expect(kirim).toBeEnabled({ timeout: 1000 });
  }).toPass();
  await kotak.press("Enter");
}

// Klik sebelum hidrasi tidak membuka dock; ulangi sampai panel tampil.
async function bukaDock(page: Page) {
  const panel = page.locator(".ai-dock-panel");
  await expect(async () => {
    const tombol = page.getByRole("button", { name: "Buka Jakpar AI" });
    if (await tombol.isVisible()) await tombol.click();
    await expect(panel).toBeVisible({ timeout: 1000 });
  }).toPass();
  return panel;
}

test("AI-E01 halaman /ai: status model, langkah muncul bertahap, grafik, tabel, dan jawaban", async ({ page }) => {
  await page.goto("/ai");
  await expect(page.locator(".ai-topbar .crumb")).toHaveText("Dispar Lakehouse · deepseek-v4.1-flash");
  await expect(page.locator(".ai-dock-btn")).toHaveCount(0);

  await tanya(page, "Berapa kunjungan wisman per tahun?");
  await expect(page.locator(".msg-user .bubble")).toHaveText("Berapa kunjungan wisman per tahun?");
  // Bertahap: langkah pertama sudah tampil sementara agen masih bekerja (jawaban belum ada).
  await expect(page.locator(".step-row").first()).toBeVisible();
  await expect(page.locator(".think-body")).toBeVisible();
  await expect(page.getByRole("button", { name: "Hentikan" })).toBeVisible();

  await expect(page.locator(".msg-bot .prose").first()).toContainText("2.754.220", { timeout: 30_000 });
  await expect(page.locator(".think-body")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Kirim" })).toBeVisible();
  const grafik = page.locator(".chart-card", { hasText: JUDUL_GRAFIK });
  await expect(grafik.locator("canvas")).toBeVisible();
  await grafik.getByTitle("Lihat SQL").click();
  await expect(grafik.locator(".sql-pre")).toContainText("SELECT");

  // Langkah ditutup otomatis setelah selesai; buka lalu lihat tabel hasil query.
  await page.locator(".act-head").click();
  await expect(page.locator(".act-sub")).toContainText("langkah");
  await page.locator(".step-row", { hasText: "baris" }).first().locator(".step-head").click();
  await expect(page.locator(".step-body .chart-card", { hasText: "Hasil query" }).locator("tbody tr").first()).toBeVisible();
});

test("AI-E02 tombol berhenti menghentikan aliran", async ({ page }) => {
  await page.goto("/ai");
  await tanya(page, "Wisman per tahun");
  await expect(page.locator(".step-row").first()).toBeVisible();
  await page.getByRole("button", { name: "Hentikan" }).click();
  // Tampil miring, bukan garis bawah mentah.
  await expect(page.locator(".msg-bot .prose").first()).toHaveText("Dihentikan.");
  await expect(page.locator(".msg-bot .prose em")).toHaveText("Dihentikan.");
  await expect(page.locator(".err-banner")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Kirim" })).toBeVisible();
});

test("AI-E03 dock: tampil di halaman lain dan menjawab di panel; nav Jakpar AI menyembunyikannya", async ({ page }) => {
  await page.goto("/docs");
  const panel = await bukaDock(page);
  await expect(panel.locator(".chat-empty h2")).toHaveText("Halo, aye Jakpar AI! 👋");
  await tanya(page, "Wisman per tahun");
  await expect(panel.locator(".msg-bot .prose").first()).toContainText("2.754.220", { timeout: 30_000 });
  await expect(panel.getByRole("button", { name: "Chat baru" })).toBeVisible();

  // Panel dock menutupi sisi kanan layar (termasuk ujung nav), seperti v2: tutup dulu.
  await panel.getByRole("button", { name: "Tutup" }).click();
  await page.locator("header nav").getByRole("link", { name: "Jakpar AI" }).click();
  await expect(page).toHaveURL(/\/ai$/);
  await expect(page.locator(".ai-dock-btn, .ai-dock-panel")).toHaveCount(0);
  await expect(page.locator(".chat-empty h2")).toHaveText("Halo, aye Jakpar AI!");
});

test("AI-E04 batas laju (429) tampil sebagai pesan ramah di percakapan", async ({ page }) => {
  await page.route("**/_api/ai/chat", (route) =>
    route.fulfill({
      status: 429,
      contentType: "application/json",
      body: JSON.stringify({ success: false, message: "Terlalu banyak permintaan. Coba lagi sebentar lagi.", errors: { code: "TOO_MANY_REQUESTS" }, meta: { request_id: "e2e" } }),
    }),
  );
  await page.goto("/ai");
  await tanya(page, "Wisman per tahun");
  await expect(page.locator(".msg-bot .prose").first()).toHaveText("Terlalu banyak permintaan. Coba lagi sebentar lagi.");
  await expect(page.locator(".err-banner")).toHaveCount(0);
});
