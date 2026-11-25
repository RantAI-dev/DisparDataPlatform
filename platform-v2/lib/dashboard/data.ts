import { q } from "@/lib/ch/client";
import { titleCase } from "@/lib/pariwisata/parse";

/**
 * Data Dashboard Statistik (menu /dashboard).
 *
 * Sejak Fase 1 Medallion (2026-11-25) seluruh fungsi di berkas ini membaca
 * `gold.mart_*` — bukan lagi `serving.*` / view `silver` mentah. Mart dibangun
 * pipeline (Dagster aset `gold_p0`) dan angkanya dijaga 1:1 oleh
 * `lakehouse/scripts/paritas_fase1.py`.
 *
 * Semua agregasi kecil tetap di ClickHouse; UInt64/Float dikonversi ke Number.
 */

export type Point = { label: string; value: number };

const safe = async <T>(p: Promise<T[]>, label: string): Promise<T[]> => {
  try {
    return await p;
  } catch (e) {
    console.error(`[dashboard] ${label}`, e);
    return [];
  }
};

/**
 * Target RPJMD 2025–2029 (Tabel III.2) indikator 2.1.c "Jumlah Tamu
 * Mancanegara" — kini dibaca dari `gold.mart_target_rpjmd`, bukan konstanta.
 * Tahun target yang belum punya realisasi (2027–2030) tetap tersedia di sana.
 */
export async function getTargetWisman(): Promise<Record<string, number>> {
  const rows = await safe(
    q<{ tahun: string; target: string }>(
      `SELECT tahun, toString(target) AS target
       FROM gold.mart_target_rpjmd
       WHERE indikator = 'wisman'
       ORDER BY tahun`,
    ),
    "gold.mart_target_rpjmd wisman",
  );
  return Object.fromEntries(rows.map((r) => [r.tahun, Number(r.target)]));
}

export type WismanData = {
  /** Deret bulanan: periode "YYYY-MM". */
  bulanan: { periode: string; tahun: string; bulan: number; jumlah: number }[];
  /** Per negara per bulan. */
  negara: { periode: string; negara: string; jumlah: number }[];
  /** Per pintu masuk per semester (sumber hanya semesteran). */
  pintu: { tahun: string; semester: number; pintu: string; jumlah: number }[];
};

export async function getWisman(): Promise<WismanData> {
  const [bulanan, negara, pintu] = await Promise.all([
    safe(
      q<{ periode: string; tahun: string; bulan: string; jumlah: string }>(
        `SELECT concat(toString(w.tahun), '-', leftPad(toString(w.bulan_no), 2, '0')) AS periode,
                toString(w.tahun) AS tahun,
                toString(w.bulan_no) AS bulan,
                toString(sum(w.jumlah)) AS jumlah
         FROM gold.mart_wisman w
         WHERE w.tahun >= 2024
         GROUP BY periode, tahun, bulan ORDER BY periode`,
      ),
      "gold.mart_wisman bulanan",
    ),
    safe(
      q<{ periode: string; negara: string; jumlah: string }>(
        `SELECT concat(toString(w.tahun), '-', leftPad(toString(w.bulan_no), 2, '0')) AS periode, w.negara AS negara,
                toString(sum(w.jumlah)) AS jumlah
         FROM gold.mart_wisman w
         WHERE w.tahun >= 2024
         GROUP BY periode, negara ORDER BY periode`,
      ),
      "gold.mart_wisman negara",
    ),
    safe(
      q<{ tahun: string; semester: string; pintu: string; jumlah: string }>(
        `SELECT toString(tahun) AS tahun, toString(semester) AS semester,
                pintu_masuk AS pintu, toString(sum(jumlah)) AS jumlah
         FROM gold.mart_wisman_pintu
         WHERE granularitas = 'semesteran' AND tahun >= 2024
         GROUP BY tahun, semester, pintu ORDER BY tahun, semester`,
      ),
      "gold.mart_wisman_pintu semesteran",
    ),
  ]);
  return {
    bulanan: bulanan.map((r) => ({ periode: r.periode, tahun: r.tahun, bulan: Number(r.bulan), jumlah: Number(r.jumlah) })),
    negara: negara.map((r) => ({ periode: r.periode, negara: r.negara, jumlah: Number(r.jumlah) })),
    pintu: pintu.map((r) => ({ tahun: r.tahun, semester: Number(r.semester), pintu: r.pintu, jumlah: Number(r.jumlah) })),
  };
}

export type LosRow = { periode: string; jenisHotel: string; jenisTamu: "Wisman" | "Wisnus"; rataRata: number };

/**
 * Rata-rata lama menginap (hari) di hotel BINTANG per bulan, per kelas & jenis tamu.
 * Hotel non-bintang belum ada di lake — menunggu rekap internal.
 */
export async function getLamaMenginap(): Promise<LosRow[]> {
  const rows = await safe(
    q<{ periode: string; jenis_hotel: string; jenis_tamu: string; rata: string }>(
      `SELECT formatDateTime(periode_data, '%Y-%m') AS periode, jenis_hotel, jenis_tamu,
              toString(avg(rata_rata)) AS rata
       FROM silver.data_rata_rata_lama_menginap_wisatawan_mancanegara_dan_wisatawan_nusantara_pada_hotel_berbintang_di_provinsi_dki_jakarta
       WHERE periode_data IS NOT NULL AND rata_rata IS NOT NULL
       GROUP BY periode, jenis_hotel, jenis_tamu ORDER BY periode`,
    ),
    "silver.lama_menginap_hotel_berbintang",
  );
  return rows.map((r) => ({
    periode: r.periode,
    jenisHotel: r.jenis_hotel,
    jenisTamu: /MANCANEGARA/i.test(r.jenis_tamu) ? "Wisman" : "Wisnus",
    rataRata: Number(r.rata),
  }));
}

export type SertifikasiRow = { tahun: string; bidang: string; jumlah: number };

/** Tenaga kerja pariwisata & ekraf tersertifikasi (program Dinas), per tahun × bidang. */
export async function getSertifikasi(): Promise<SertifikasiRow[]> {
  const rows = await safe(
    q<{ tahun: string; bidang: string; jumlah: string }>(
      `SELECT toString(periode_data) AS tahun,
              trimBoth(replaceRegexpAll(replaceRegexpAll(upper(bidang), '\\\\s+AMP\\\\s+', ' DAN '), '\\\\s+', ' ')) AS bidang,
              toString(sum(jumlah_peserta)) AS jumlah
       FROM (
         SELECT periode_data, bidang, jumlah_peserta FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi
         UNION ALL
         SELECT periode_data, bidang, jumlah_peserta FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi_tahun_2023_dan_2024
       )
       WHERE bidang IS NOT NULL
       GROUP BY tahun, bidang ORDER BY tahun`,
    ),
    "silver.tenaga_kerja_tersertifikasi",
  );
  return rows.map((r) => ({ tahun: r.tahun, bidang: r.bidang, jumlah: Number(r.jumlah) }));
}

export type WisnusRow = { periode: string; tahun: string; bulan: number; kota: string; jumlah: number };

/** Perjalanan wisnus bulanan per kota/kabupaten TUJUAN (BPS, dataset sekunder). */
export async function getWisnusKotaTujuan(): Promise<WisnusRow[]> {
  const rows = await safe(
    q<{ periode: string; kota: string; jumlah: string }>(
      `SELECT periode, kota, toString(sum(jumlah)) AS jumlah
       FROM gold.mart_wisnus
       GROUP BY periode, kota ORDER BY periode, kota`,
    ),
    "gold.mart_wisnus",
  );
  return rows.map((r) => ({
    periode: r.periode,
    tahun: r.periode.slice(0, 4),
    bulan: Number(r.periode.slice(5, 7)),
    kota: r.kota,
    jumlah: Number(r.jumlah),
  }));
}

export type DestinasiRow = {
  periode: string;
  tahun: string;
  bulan: number;
  destinasi: string;
  jenis: "Wisnus" | "Wisman";
  /** null = baris ada tetapi angkanya tidak dilaporkan (bukan nol). */
  jumlah: number | null;
};

/** Kunjungan bulanan ke obyek wisata per jenis wisatawan (SDI Disparekraf). */
export async function getKunjunganDestinasi(): Promise<DestinasiRow[]> {
  const rows = await safe(
    q<{ periode: string; destinasi: string; jenis: string; jumlah: string | null }>(
      // sum() mengabaikan NULL dan memberi 0; NULL dipertahankan bila tak satu pun nilai dilaporkan.
      `SELECT periode, destinasi, jenis,
              if(count(jumlah) = 0, NULL, toString(sum(jumlah))) AS jumlah
       FROM gold.mart_kunjungan_dtw
       GROUP BY periode, destinasi, jenis ORDER BY periode, destinasi`,
    ),
    "gold.mart_kunjungan_dtw",
  );
  return rows.map((r) => ({
    periode: r.periode,
    tahun: r.periode.slice(0, 4),
    bulan: Number(r.periode.slice(5, 7)),
    destinasi: titleCase(r.destinasi),
    jenis: r.jenis === "Wisman" ? "Wisman" : "Wisnus",
    jumlah: r.jumlah == null ? null : Number(r.jumlah),
  }));
}

export type PintuBulananRow = { periode: string; pintu: string; jumlah: number };

/** Wisman bulanan per pintu masuk (BPS, dataset sekunder) — menggantikan data semesteran bila tersedia. */
export async function getPintuBulanan(): Promise<PintuBulananRow[]> {
  const rows = await safe(
    q<{ periode: string; pintu: string; jumlah: string }>(
      `SELECT concat(toString(tahun), '-', leftPad(toString(bulan_no), 2, '0')) AS periode,
              pintu_masuk AS pintu, toString(sum(jumlah)) AS jumlah
       FROM gold.mart_wisman_pintu
       WHERE granularitas = 'bulanan'
       GROUP BY periode, pintu ORDER BY periode`,
    ),
    "gold.mart_wisman_pintu bulanan",
  );
  return rows.map((r) => ({ periode: r.periode, pintu: r.pintu, jumlah: Number(r.jumlah) }));
}

// ── PDRB Ekonomi Kreatif ────────────────────────────────────────────────────

export type PdrbEkrafData = {
  /** Periode makro berurutan: "2017" … "2024", "S1 2025". */
  periode: string[];
  adhbEkraf: number[];
  adhbDki: number[];
  kontribusi: number[];
  adhkEkraf: number[];
  tumbuhEkraf: number[];
  tumbuhNonEkraf: number[];
  tumbuhDki: number[];
  /** Periode yang tersedia untuk rincian subsektor. */
  subPeriode: string[];
  /** Subsektor × periode; `adhb`/`adhk`/`tumbuh` sejajar dengan `subPeriode`. */
  subsektor: { nama: string; adhb: number[]; adhk: number[]; tumbuh: number[] }[];
  /** Target kontribusi RPJMD 2025–2029 (persen). */
  target: Record<string, number>;
};

const angka = (v: string | null): number => (v == null ? 0 : Number(v));

/**
 * PDRB Ekonomi Kreatif DKI — dulu array statis `lib/dashboard/pdrb-ekraf.ts`,
 * kini satu query ke `gold.mart_pdrb_ekraf` (cakupan makro/subsektor) +
 * `gold.mart_target_rpjmd`. Sumber angka: BPS × Disparekraf (sama seperti dulu).
 */
export async function getPdrbEkraf(): Promise<PdrbEkrafData> {
  const [makro, sub, target] = await Promise.all([
    safe(
      q<Record<string, string | null>>(
        `SELECT periode, toString(adhb) AS adhb, toString(adhb_dki) AS adhb_dki,
                toString(kontribusi) AS kontribusi, toString(adhk) AS adhk,
                toString(tumbuh) AS tumbuh, toString(tumbuh_non_ekraf) AS tumbuh_non_ekraf,
                toString(tumbuh_dki) AS tumbuh_dki
         FROM gold.mart_pdrb_ekraf
         WHERE cakupan = 'makro'
         ORDER BY periode`,
      ),
      "gold.mart_pdrb_ekraf makro",
    ),
    safe(
      q<Record<string, string | null>>(
        `SELECT periode, subsektor, toString(adhb) AS adhb, toString(adhk) AS adhk,
                toString(tumbuh) AS tumbuh
         FROM gold.mart_pdrb_ekraf
         WHERE cakupan = 'subsektor'
         ORDER BY periode, urut`,
      ),
      "gold.mart_pdrb_ekraf subsektor",
    ),
    safe(
      q<{ tahun: string; target: string }>(
        `SELECT tahun, toString(target) AS target
         FROM gold.mart_target_rpjmd
         WHERE indikator = 'kontribusi_ekraf'
         ORDER BY tahun`,
      ),
      "gold.mart_target_rpjmd kontribusi",
    ),
  ]);

  const subPeriode = Array.from(new Set(sub.map((r) => String(r.periode))));
  const perSubsektor = new Map<string, { adhb: number[]; adhk: number[]; tumbuh: number[] }>();
  for (const nama of new Set(sub.map((r) => String(r.subsektor)))) {
    perSubsektor.set(nama, {
      adhb: subPeriode.map((p) => angka(sub.find((r) => r.periode === p && r.subsektor === nama)?.adhb ?? null)),
      adhk: subPeriode.map((p) => angka(sub.find((r) => r.periode === p && r.subsektor === nama)?.adhk ?? null)),
      tumbuh: subPeriode.map((p) => angka(sub.find((r) => r.periode === p && r.subsektor === nama)?.tumbuh ?? null)),
    });
  }
  const urutanNama = [...new Set(sub.map((r) => String(r.subsektor)))];

  return {
    periode: makro.map((r) => String(r.periode)),
    adhbEkraf: makro.map((r) => angka(r.adhb)),
    adhbDki: makro.map((r) => angka(r.adhb_dki)),
    kontribusi: makro.map((r) => angka(r.kontribusi)),
    adhkEkraf: makro.map((r) => angka(r.adhk)),
    tumbuhEkraf: makro.map((r) => angka(r.tumbuh)),
    tumbuhNonEkraf: makro.map((r) => angka(r.tumbuh_non_ekraf)),
    tumbuhDki: makro.map((r) => angka(r.tumbuh_dki)),
    subPeriode,
    subsektor: urutanNama.map((nama) => ({ nama, ...perSubsektor.get(nama)! })),
    target: Object.fromEntries(target.map((r) => [r.tahun, Number(r.target)])),
  };
}

export type TkEkraf = {
  /** DKI per tahun: total, laki-laki, perempuan, dan total nasional (jumlah seluruh provinsi). */
  dki: { tahun: string; total: number; laki: number; perempuan: number; nasional: number }[];
  /** Nasional per subsektor per tahun (rincian subsektor per provinsi belum dipublikasikan). */
  subsektorNasional: { tahun: string; subsektor: string; jumlah: number }[];
};

/** Tenaga kerja ekonomi kreatif — Satu Data Ekraf (Kemenekraf, olahan Sakernas BPS). */
export async function getTenagaKerjaEkraf(): Promise<TkEkraf> {
  const [dki, sub] = await Promise.all([
    safe(
      q<{ tahun: string; total: string; laki: string; perempuan: string; nasional: string }>(
        `SELECT toString(toUInt16(tahun)) AS tahun,
                toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Total')) AS total,
                toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Laki-laki')) AS laki,
                toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Perempuan')) AS perempuan,
                toString(sumIf(jumlah_tenaga_kerja, jenis_kelamin = 'Total')) AS nasional
         FROM silver.tenaga_kerja_ekraf_per_provinsi
         WHERE tahun IS NOT NULL
         GROUP BY tahun ORDER BY tahun`,
      ),
      "silver.tenaga_kerja_ekraf_per_provinsi",
    ),
    safe(
      q<{ tahun: string; subsektor: string; jumlah: string }>(
        `SELECT toString(toUInt16(tahun)) AS tahun, subsektor, toString(sum(jumlah_tenaga_kerja)) AS jumlah
         FROM silver.tenaga_kerja_ekraf_per_subsektor_nasional
         WHERE tahun IS NOT NULL AND subsektor IS NOT NULL
         GROUP BY tahun, subsektor ORDER BY tahun`,
      ),
      "silver.tenaga_kerja_ekraf_per_subsektor_nasional",
    ),
  ]);
  return {
    dki: dki.map((r) => ({ tahun: r.tahun, total: Number(r.total), laki: Number(r.laki), perempuan: Number(r.perempuan), nasional: Number(r.nasional) })),
    subsektorNasional: sub.map((r) => ({ tahun: r.tahun, subsektor: r.subsektor, jumlah: Number(r.jumlah) })),
  };
}

/** Pelaku ekraf berdomisili DKI yang terdaftar di EKRAF Hub, per subsektor (bukan jumlah tenaga kerja). */
export async function getSebaranPelakuEkrafDki(): Promise<{ subsektor: string; jumlah: number }[]> {
  const rows = await safe(
    q<{ subsektor: string; jumlah: string }>(
      `SELECT subsektor, toString(count()) AS jumlah
       FROM silver.sebaran_pelaku_ekraf_jakarta
       WHERE subsektor IS NOT NULL
       GROUP BY subsektor ORDER BY count() DESC`,
    ),
    "silver.sebaran_pelaku_ekraf_jakarta",
  );
  return rows.map((r) => ({ subsektor: r.subsektor, jumlah: Number(r.jumlah) }));
}
