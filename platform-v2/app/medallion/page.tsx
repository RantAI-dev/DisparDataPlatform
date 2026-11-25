import type { Metadata } from "next";
import Link from "next/link";

import { katalogMedallion, katalogRingkas, type KatalogRow } from "@/lib/ch/store";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Medallion Explorer — Lakehouse Disparekraf DKI Jakarta",
  description:
    "Katalog jujur lapisan Bronze, Silver SDI, Silver Core, dan Gold: jumlah baris, domain, kualitas, karantina, dan garis keturunan.",
};

const LAPIS: Record<KatalogRow["layer"], { label: string; note: string; kelas: string }> = {
  bronze: {
    label: "Bronze",
    note: "salinan mentah apa adanya (Apache Iceberg) — tidak dibaca aplikasi",
    kelas: "bg-[#f6ebe1] text-[#8a5223]",
  },
  silver_sdi: {
    label: "Silver SDI",
    note: "view auto-typed 1:1 dataset SDI — dibaca explorer /sdi & ekspor",
    kelas: "bg-[#eef1f5] text-[#4a5a6b]",
  },
  silver_core: {
    label: "Silver Core",
    note: "dimensi, fakta, dan entitas kurasi untuk mart Gold",
    kelas: "bg-[#e9eef7] text-[#3f5372]",
  },
  gold: {
    label: "Gold",
    note: "mart siap-saji yang dibaca dashboard (<50 ms)",
    kelas: "bg-[#fbf0d6] text-[#8a6a12]",
  },
};

const URUTAN: KatalogRow["layer"][] = ["bronze", "silver_sdi", "silver_core", "gold"];

function angka(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return n.toLocaleString("id-ID");
}

function waktu(iso: string | null): string {
  if (!iso) return "—";
  return iso.slice(0, 16).replace("T", " ");
}

/** Badge kualitas: hijau bila tidak ada fail, kuning bila ada warn, merah bila fail. */
function badgeKualitas(r: KatalogRow) {
  const { quality_pass: p, quality_warn: w, quality_fail: f, jumlah_karantina: k } = r;
  if (!p && !w && !f && !k) return <span className="text-ink-muted-48">—</span>;
  return (
    <span className="tabular whitespace-nowrap">
      <span className="text-emerald-700">{p}</span>
      <span className="text-ink-muted-48"> / </span>
      <span className={w ? "text-amber-700" : "text-ink-muted-48"}>{w}</span>
      <span className="text-ink-muted-48"> / </span>
      <span className={f ? "text-red-700" : "text-ink-muted-48"}>{f}</span>
      {k > 0 && <span className="text-red-700"> · karantina {angka(k)}</span>}
    </span>
  );
}

export default async function MedallionPage({
  searchParams,
}: {
  searchParams: Promise<{ domain?: string; layer?: string }>;
}) {
  const sp = await searchParams;
  const domain = sp.domain ?? "";
  const layer = sp.layer ?? "";

  let rows: KatalogRow[] = [];
  let ringkas: Awaited<ReturnType<typeof katalogRingkas>> = { lapis: [], domain: [], kualitas: [] };
  let galat: string | null = null;
  try {
    [rows, ringkas] = await Promise.all([katalogMedallion(), katalogRingkas()]);
  } catch (e) {
    galat = String(e);
  }

  const domainPilihan = ringkas.domain.map((d) => d.domain);
  const tersaring = rows.filter(
    (r) => (!domain || r.domain === domain) && (!layer || r.layer === layer),
  );
  const totalBaris = tersaring.reduce((n, r) => n + (r.jumlah_baris ?? 0), 0);

  return (
    <main className="mx-auto max-w-[1240px] px-6 pb-24 pt-28">
      <header className="mb-8">
        <p className="apple-caption text-ink-muted-48">Lakehouse · arsitektur medallion</p>
        <h1 className="apple-title mt-2 text-ink">Medallion Explorer</h1>
        <p className="mt-3 max-w-[760px] apple-caption text-ink-muted-80">
          Katalog ini dibangun pipeline Dagster (<code>gold.mart_katalog_medallion</code>) dari katalog
          ClickHouse, kualitas tiap cek, karantina, dan garis keturunan mart — bukan tebakan aplikasi.
          Angka baris Bronze/Silver berasal dari snapshot ingest terakhir; Gold dihitung langsung.
        </p>
      </header>

      {galat && (
        <div className="mb-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          Katalog belum bisa dibaca: {galat}
        </div>
      )}

      {/* Hitungan kumulatif per lapis */}
      <section className="mb-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {URUTAN.map((l) => {
          const info = LAPIS[l];
          const isi = ringkas.lapis.find((x) => x.layer === l);
          const aktif = layer === l;
          return (
            <Link
              key={l}
              href={`/medallion?${new URLSearchParams({ ...(domain ? { domain } : {}), ...(aktif ? {} : { layer: l }) })}`}
              className={`rounded-2xl border p-5 transition ${
                aktif ? "border-ink bg-white shadow-sm" : "border-black/10 bg-white/70 hover:border-black/25"
              }`}
            >
              <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ${info.kelas}`}>
                {info.label}
              </span>
              <div className="apple-title-tight mt-3 text-ink tabular">{angka(isi?.jumlah ?? 0)}</div>
              <div className="apple-caption text-ink-muted-48">objek · {angka(isi?.baris ?? 0)} baris</div>
              <p className="mt-2 text-xs leading-5 text-ink-muted-48">{info.note}</p>
            </Link>
          );
        })}
      </section>

      {/* Filter 11 domain */}
      <section className="mb-6">
        <div className="mb-2 flex items-baseline justify-between">
          <h2 className="apple-caption-strong text-ink">11 domain baku</h2>
          {domain && (
            <Link href="/medallion" className="text-xs text-ink-muted-48 underline">
              hapus filter
            </Link>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {domainPilihan.map((d) => {
            const n = ringkas.domain.find((x) => x.domain === d)?.jumlah ?? 0;
            const aktif = domain === d;
            return (
              <Link
                key={d}
                href={`/medallion?${new URLSearchParams({ ...(aktif ? {} : { domain: d }), ...(layer ? { layer } : {}) })}`}
                className={`rounded-full border px-3 py-1.5 text-xs transition ${
                  aktif
                    ? "border-ink bg-ink text-white"
                    : "border-black/10 bg-white text-ink-muted-80 hover:border-black/30"
                }`}
              >
                {d} <span className="tabular opacity-60">{n}</span>
              </Link>
            );
          })}
        </div>
      </section>

      {/* Kualitas & karantina per lapis */}
      <section className="mb-8 overflow-hidden rounded-2xl border border-black/10 bg-white">
        <div className="border-b border-black/5 px-5 py-3 apple-caption-strong text-ink">
          Kualitas &amp; karantina
        </div>
        <div className="grid gap-px bg-black/5 sm:grid-cols-2 lg:grid-cols-4">
          {ringkas.kualitas.map((k) => (
            <div key={k.layer} className="bg-white px-5 py-4">
              <div className="apple-caption text-ink-muted-48">{LAPIS[k.layer as KatalogRow["layer"]].label}</div>
              <div className="mt-1 text-sm tabular">
                <span className="text-emerald-700">{angka(k.pass)} pass</span>
                <span className="text-ink-muted-48"> · </span>
                <span className="text-amber-700">{angka(k.warn)} warn</span>
                <span className="text-ink-muted-48"> · </span>
                <span className="text-red-700">{angka(k.fail)} fail</span>
              </div>
              <div className="mt-1 text-xs text-ink-muted-48">
                {angka(k.karantina)} baris dikarantina
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Daftar objek */}
      <section className="overflow-hidden rounded-2xl border border-black/10 bg-white">
        <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-black/5 px-5 py-3">
          <span className="apple-caption-strong text-ink">
            {angka(tersaring.length)} objek
            {domain ? ` · ${domain}` : ""}
            {layer ? ` · ${LAPIS[layer as KatalogRow["layer"]].label}` : ""}
          </span>
          <span className="apple-caption text-ink-muted-48 tabular">total {angka(totalBaris)} baris</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="bg-[#faf9f7] text-xs uppercase tracking-wide text-ink-muted-48">
                <th className="px-4 py-2 font-medium">Lapis</th>
                <th className="px-4 py-2 font-medium">Tabel</th>
                <th className="px-4 py-2 font-medium">Domain</th>
                <th className="px-4 py-2 text-right font-medium">Baris</th>
                <th className="px-4 py-2 font-medium">Terakhir update</th>
                <th className="px-4 py-2 font-medium">Pass / warn / fail</th>
                <th className="px-4 py-2 font-medium">Hulu</th>
                <th className="px-4 py-2 font-medium">Mart hilir</th>
              </tr>
            </thead>
            <tbody>
              {tersaring.slice(0, 400).map((r) => (
                <tr key={`${r.layer}.${r.namespace}.${r.nama_tabel}`} className="border-t border-black/5 align-top">
                  <td className="px-4 py-2">
                    <span className={`inline-block rounded-full px-2 py-0.5 text-[11px] ${LAPIS[r.layer].kelas}`}>
                      {LAPIS[r.layer].label}
                    </span>
                  </td>
                  <td className="px-4 py-2">
                    <div className="font-medium text-ink">{r.nama_tabel}</div>
                    <div className="max-w-[320px] truncate text-xs text-ink-muted-48" title={r.judul}>
                      {r.judul}
                    </div>
                  </td>
                  <td className="max-w-[180px] px-4 py-2 text-xs text-ink-muted-80">{r.domain}</td>
                  <td className="px-4 py-2 text-right tabular text-ink-muted-80">{angka(r.jumlah_baris)}</td>
                  <td className="whitespace-nowrap px-4 py-2 text-xs tabular text-ink-muted-48">
                    {waktu(r.terakhir_update)}
                  </td>
                  <td className="px-4 py-2 text-xs">{badgeKualitas(r)}</td>
                  <td className="max-w-[220px] px-4 py-2 text-xs text-ink-muted-48">
                    {r.upstream_tables.length ? r.upstream_tables.slice(0, 3).join(", ") : "—"}
                    {r.upstream_tables.length > 3 && ` +${r.upstream_tables.length - 3}`}
                  </td>
                  <td className="max-w-[200px] px-4 py-2 text-xs text-ink-muted-48">
                    {r.downstream_marts.length ? r.downstream_marts.join(", ") : "—"}
                  </td>
                </tr>
              ))}
              {!tersaring.length && !galat && (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-sm text-ink-muted-48">
                    Tidak ada objek pada filter ini.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {tersaring.length > 400 && (
          <div className="border-t border-black/5 px-5 py-3 text-xs text-ink-muted-48">
            Menampilkan 400 objek pertama dari {angka(tersaring.length)} — persempit dengan filter domain
            atau lapis.
          </div>
        )}
      </section>

      <p className="mt-6 text-xs leading-6 text-ink-muted-48">
        Garis keturunan dihitung dari <code>create_table_query</code> view Silver dan SELECT mart
        (<code>lakehouse/transform/marts_p0.py</code>, <code>marts_p1.py</code>). Mart yang dibangun berkas
        khusus (atlas spasial, kesiapan GCI/GPCI) memakai daftar sumber dari berkasnya sendiri. Angka
        baris Bronze/Silver = snapshot ingestion terakhir, bukan hitung langsung.
      </p>
    </main>
  );
}
