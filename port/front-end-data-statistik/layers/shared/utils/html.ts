/** Escape teks untuk HTML popup Leaflet (`esc` di GmtiMapView.tsx v2). */
export function escHtml(v: string): string {
  return v.replace(/[&<>"]/g, (c) => (c === "&" ? "&amp;" : c === "<" ? "&lt;" : c === ">" ? "&gt;" : "&quot;"));
}

/** Origin semu untuk mengurai jalur internal (`/…`) di `urlAman`. */
const ASAL_INTERNAL = "http://portal.invalid";

/**
 * Alamat dari data untuk atribut `href`: hanya URL http(s) atau jalur internal (`/…`, bukan `//…`).
 * Skema lain (`javascript:`, `data:`, …) menghasilkan `undefined`, sehingga Vue tidak memasang
 * `href` sama sekali dan tautan tampil sebagai teks biasa. Data tautan berasal dari sumber luar
 * (OSM, TripAdvisor, situs penyelenggara) yang tidak bisa dipercaya penuh.
 */
export function urlAman(v: string | null | undefined): string | undefined {
  const s = v?.trim();
  if (!s) return undefined;
  try {
    // Jalur internal diurai seperti browser (tab/baris baru dibuang, `\` = `/`), jadi `/\t/x` atau
    // `/\\x` yang ternyata menunjuk host lain ditolak.
    if (s.startsWith("/")) return new URL(s, ASAL_INTERNAL).origin === ASAL_INTERNAL ? s : undefined;
    const { protocol } = new URL(s);
    return protocol === "http:" || protocol === "https:" ? s : undefined;
  } catch {
    return undefined;
  }
}

const HOST_PETA = new Set(["www.google.com", "maps.google.com"]);

/**
 * Alamat `src` iframe peta dari data: hanya Google Maps (https, host Google, jalur `/maps…`).
 * Iframe menjalankan `javascript:` di origin portal, jadi aturannya lebih sempit dari `urlAman`.
 */
export function urlPetaAman(v: string | null | undefined): string | undefined {
  const s = urlAman(v);
  if (!s || s.startsWith("/")) return undefined;
  const u = new URL(s);
  return u.protocol === "https:" && HOST_PETA.has(u.hostname) && u.pathname.startsWith("/maps") ? s : undefined;
}
