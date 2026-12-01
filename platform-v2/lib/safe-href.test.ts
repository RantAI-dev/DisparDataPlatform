import assert from "node:assert/strict";
import { test } from "node:test";
import { safeHref } from "./safe-href.ts";

test("http(s) dan jalur internal diterima", () => {
  for (const url of ["https://dispar.rantai.dev/docs", "http://x.test/a?b=1&c=2", "/katalog", "/ai?q=1#x"])
    assert.equal(safeHref(url), url);
});

test("skema lain, host lain lewat jalur internal, dan kosong ditolak", () => {
  for (const url of [
    "javascript:alert(1)",
    "JavaScript:alert(1)",
    " javascript:alert(1)",
    "java\tscript:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "vbscript:x",
    "//evil.test/x",
    "/\\evil.test",
    "/\t/evil.test",
    "relatif/tanpa-garis",
    "",
    "   ",
    null,
    undefined,
  ])
    assert.equal(safeHref(url), undefined, String(url));
});
