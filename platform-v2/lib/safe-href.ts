/** Origin semu untuk mengurai jalur internal (`/…`) di `safeHref`. */
const INTERNAL_ORIGIN = "http://app.invalid";

/**
 * Alamat untuk atribut `href` dari teks yang tidak bisa dipercaya penuh (mis. jawaban LLM):
 * hanya URL http(s) atau jalur internal (`/…`, bukan `//…`). Skema lain (`javascript:`,
 * `data:`, …) menghasilkan `undefined`.
 */
export function safeHref(v: string | null | undefined): string | undefined {
  const s = v?.trim();
  if (!s) return undefined;
  try {
    // Jalur internal diurai seperti browser (tab/baris baru dibuang, `\` = `/`), jadi `/\t/x` atau
    // `/\\x` yang ternyata menunjuk host lain ditolak.
    if (s.startsWith("/")) return new URL(s, INTERNAL_ORIGIN).origin === INTERNAL_ORIGIN ? s : undefined;
    const { protocol } = new URL(s);
    return protocol === "http:" || protocol === "https:" ? s : undefined;
  } catch {
    return undefined;
  }
}
