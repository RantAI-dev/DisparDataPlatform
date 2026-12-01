// Kartu indikator pariwisata di /gci (IndikatorGciOfficial) di runtime Nuxt: kartu ber-href harus
// menjadi tautan sungguhan, bukan elemen <nuxtlink> mentah yang tidak bisa diklik.
import { describe, expect, it } from "vitest";
import { mountSuspended } from "@nuxt/test-utils/runtime";
import IndikatorGciOfficial from "../../layers/indikator/components/IndikatorGciOfficial.vue";
import type { GciResmi, KartuResmi } from "../../layers/indikator/composables/useIndikator";

const kartu = (label: string, href: string | null): KartuResmi => ({ label, nilai: "1", satuan: "x", tahun: "2025", sumber: "SDI", catatan: null, href });

const data: GciResmi = {
  ranking: { cultural: { y2024: 50, y2025: 48 }, overall: { y2024: 70, y2025: 69 }, sumber: { label: "Kearney", url: "https://www.kearney.com" }, catatan: "-" },
  kartu: [kartu("Jumlah Museum", null), kartu("Seni Visual & Pertunjukan", "/gci/pariwisata/seni-pertunjukan"), kartu("Berbahaya", "javascript:alert(1)")],
};

describe("IndikatorGciOfficial", () => {
  it("kartu ber-href internal menjadi <a href>, kartu lain tetap <div> tanpa 'Lihat detail'", async () => {
    const w = await mountSuspended(IndikatorGciOfficial, { props: { data } });
    expect(w.html()).not.toContain("<nuxtlink");
    const tautan = w.findAll(".grid a");
    expect(tautan.map((a) => a.attributes("href"))).toEqual(["/gci/pariwisata/seni-pertunjukan"]);
    expect(tautan[0]!.text()).toContain("Lihat detail");
    expect(w.text().match(/Lihat detail/g)).toHaveLength(1);
  });
});
