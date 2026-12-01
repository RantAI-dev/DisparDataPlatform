import { describe, expect, it } from "vitest";
import { escHtml, urlAman } from "../../layers/shared/utils/html";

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
