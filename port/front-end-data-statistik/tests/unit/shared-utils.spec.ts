import { describe, expect, it } from "vitest";
import { DICT, translate } from "../../layers/shared/utils/i18n-dict";
import { navAktif } from "../../layers/shared/utils/dashboard-menu";
import { SUBSEKTOR_FALLBACK, warnaSubsektor } from "../../layers/shared/utils/palettes";
import { fmtSel } from "../../layers/shared/utils/format";

describe("i18n", () => {
  it("kamus berisi 143 kunci id dan en yang sama", () => {
    expect(Object.keys(DICT.id)).toHaveLength(143);
    expect(Object.keys(DICT.en).sort()).toEqual(Object.keys(DICT.id).sort());
  });

  it("translate: fallback ke en lalu kunci, dan mengisi {var}", () => {
    expect(translate("id", "nav.switch_to")).toBe("EN");
    expect(translate("en", "nav.switch_to")).toBe("ID");
    expect(translate("id", "tidak.ada")).toBe("tidak.ada");
    expect(translate("en", "footer.copyright", { year: 2026 })).toContain("2026");
  });
});

describe("navAktif", () => {
  it("cocok persis atau awalan dengan garis miring", () => {
    expect(navAktif("/sdi", "/sdi")).toBe(true);
    expect(navAktif("/sdi/wisman", "/sdi")).toBe(true);
    expect(navAktif("/sdikit", "/sdi")).toBe(false);
  });
});

describe("warnaSubsektor", () => {
  it("menormalkan nama dan alias, tak dikenal → abu-abu", () => {
    expect(warnaSubsektor("Kuliner")).toBe("#ed6b23");
    expect(warnaSubsektor("TV & Radio")).toBe("#0369a1");
    expect(warnaSubsektor("Aplikasi & Game Developer")).toBe("#2563eb");
    expect(warnaSubsektor("lainnya")).toBe(SUBSEKTOR_FALLBACK);
    // penulisan EKRAF Hub/Kemenekraf
    expect(warnaSubsektor("Fesyen")).toBe(warnaSubsektor("Fashion"));
    expect(warnaSubsektor("Aplikasi")).toBe("#2563eb");
  });
});

describe("fmtSel (sel tabel dataset)", () => {
  it("kosong → —, digit > 4 diformat id-ID, tahun dibiarkan", () => {
    expect([fmtSel("x", null), fmtSel("x", ""), fmtSel("tahun", "2024"), fmtSel("nilai", "162594340999"), fmtSel("nilai", 48421), fmtSel("x", "12.5")]).toEqual([
      "—",
      "—",
      "2024",
      "162.594.340.999",
      "48.421",
      "12.5",
    ]);
  });

  it("pengenal tampil utuh: NIB, telepon, kode, dan nilai berawalan 0", () => {
    expect(fmtSel("nib", "0222010232817")).toBe("0222010232817");
    expect(fmtSel("nib", "9120002311234")).toBe("9120002311234");
    expect(fmtSel("no_telepon", "62215551234")).toBe("62215551234");
    expect(fmtSel("kode_kbli", "56101")).toBe("56101");
    expect(fmtSel("jumlah", "0812345678")).toBe("0812345678");
    expect(fmtSel("identitas", "123456")).toBe("123.456");
  });
});
