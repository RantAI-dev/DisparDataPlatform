// Halaman pariwisata GCI saat Data API gagal dan snapshot belum ada: tampil halaman galat 503,
// bukan halaman kosong tanpa judul maupun pesan (temuan uji serah terima N2).
import { afterEach, describe, expect, it } from "vitest";
import { mockNuxtImport, mountSuspended } from "@nuxt/test-utils/runtime";
import KulinerMichelin from "../../layers/indikator/pages/gci/pariwisata/kuliner-michelin.vue";
import SeniPertunjukan from "../../layers/indikator/pages/gci/pariwisata/seni-pertunjukan.vue";
import WisatawanInternasional from "../../layers/indikator/pages/gci/pariwisata/wisatawan-internasional.vue";

const gagal = () => Promise.reject(new Error("Sumber data sedang tidak tersedia."));
mockNuxtImport("useIndikator", () => () => ({ kulinerMichelin: gagal, seniPertunjukan: gagal, wisatawanInternasional: gagal }));

describe("halaman pariwisata GCI saat Data API gagal", () => {
  afterEach(() => clearError());

  it.each([
    ["kuliner-michelin", KulinerMichelin],
    ["seni-pertunjukan", SeniPertunjukan],
    ["wisatawan-internasional", WisatawanInternasional],
  ])("%s melempar galat 503", async (_, halaman) => {
    // Galat fatal di setup ditangani Nuxt (halaman galat), bukan dilempar ke pemanggil mount.
    await mountSuspended(halaman).catch(() => undefined);
    expect(useError().value).toMatchObject({ statusCode: 503 });
  });
});
