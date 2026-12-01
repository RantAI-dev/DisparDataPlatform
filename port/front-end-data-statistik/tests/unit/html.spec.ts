import { describe, expect, it } from "vitest";
import { escHtml, urlAman, urlPetaAman } from "../../layers/shared/utils/html";

describe("urlAman", () => {
  it("meneruskan URL http(s) dan jalur internal apa adanya", () => {
    expect(urlAman("https://www.tripadvisor.com/Attraction_Review-g294229")).toBe("https://www.tripadvisor.com/Attraction_Review-g294229");
    expect(urlAman("http://contoh.id/a?b=1")).toBe("http://contoh.id/a?b=1");
    expect(urlAman("  https://contoh.id  ")).toBe("https://contoh.id");
    expect(urlAman("/sdi/data-jumlah-wisatawan")).toBe("/sdi/data-jumlah-wisatawan");
  });

  it("menolak skema berbahaya, alamat protokol-relatif, dan nilai kosong", () => {
    for (const v of [
      "javascript:alert(1)",
      "JavaScript:alert(1)",
      " javascript:alert(1)",
      "java\tscript:alert(1)",
      "data:text/html,<script>alert(1)</script>",
      "vbscript:msgbox(1)",
      "//jahat.example/x",
      "/\\jahat.example",
      "/\t/jahat.example",
      "/\n/jahat.example",
      "\t//jahat.example",
      "contoh.id/tanpa-skema",
      "",
      "   ",
      null,
      undefined,
    ]) {
      expect(urlAman(v)).toBeUndefined();
    }
  });

  it("hasilnya tetap di-escape di HTML popup", () => {
    expect(escHtml(urlAman('https://contoh.id/?q="x"&y=<b>')!)).toBe("https://contoh.id/?q=&quot;x&quot;&amp;y=&lt;b&gt;");
  });
});

describe("urlPetaAman", () => {
  it("hanya meloloskan embed Google Maps lewat https", () => {
    const embed = "https://www.google.com/maps?q=Toscana%2C%20Jl.%20Kemang%20Raya&output=embed";
    expect(urlPetaAman(embed)).toBe(embed);
    expect(urlPetaAman("https://maps.google.com/maps?q=-6.2,106.8&z=16&output=embed")).toBe("https://maps.google.com/maps?q=-6.2,106.8&z=16&output=embed");
    for (const v of [
      "javascript:alert(1)",
      "http://www.google.com/maps?q=x",
      "https://www.google.com/search?q=x",
      "https://evil.example/maps?q=x",
      "https://www.google.com.evil.example/maps",
      "/maps?q=x",
      null,
    ]) {
      expect(urlPetaAman(v)).toBeUndefined();
    }
  });
});
