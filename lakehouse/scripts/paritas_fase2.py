"""Paritas Fase 2: setiap mart P1 vs sumber/fungsi yang tayang sekarang.

Sama seperti `paritas_fase1.py`: setiap pemeriksaan mengambil dua himpunan baris
yang BENTUKNYA SAMA — satu dari sumber lama (Silver/Bronze/berkas TS statis),
satu dari mart baru — lalu membandingkannya sebagai multiset. Selisih harus 0;
perbedaan yang memang perbaikan harus dilaporkan terpisah, bukan disembunyikan.

Kolom angka dinormalkan (`9`, `9.0` dianggap sama). Kredensial dibaca dari env
CH_URL/CH_USER/CH_PASSWORD (akun `dispar`) dan TIDAK pernah dicetak.

    python lakehouse/scripts/paritas_fase2.py [--detail]

Kode keluar 0 = semua selisih 0.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from paritas_fase1 import bandingkan, baris, klien  # noqa: E402  (skrip sebelah)

# ── Pemeriksaan ─────────────────────────────────────────────────────────────
# (nama, keterangan sumber lama, SQL lama, SQL baru, indeks kolom angka)

PEMERIKSAAN: list[tuple[str, str, str, str, tuple[int, ...]]] = [
    # 2.1.2 Tenaga kerja — dibaca `getTenagaKerjaEkraf` & `getSebaranPelakuEkrafDki`
    # sebelum Fase 2 (silver.tenaga_kerja_ekraf_per_provinsi dst).
    (
        "mart_tenaga_kerja/dki",
        "silver.tenaga_kerja_ekraf_per_provinsi (getTenagaKerjaEkraf().dki)",
        """SELECT toString(toUInt16(tahun)),
                  toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Total')),
                  toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Laki-laki')),
                  toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Perempuan')),
                  toString(sumIf(jumlah_tenaga_kerja, jenis_kelamin = 'Total'))
           FROM silver.tenaga_kerja_ekraf_per_provinsi
           WHERE tahun IS NOT NULL
           GROUP BY tahun""",
        """SELECT tahun, toString(total), toString(laki), toString(perempuan), toString(nasional)
           FROM gold.mart_tenaga_kerja WHERE cakupan = 'dki'""",
        (0, 1, 2, 3, 4),
    ),
    (
        "mart_tenaga_kerja/subsektor_nasional",
        "silver.tenaga_kerja_ekraf_per_subsektor_nasional (getTenagaKerjaEkraf().subsektorNasional)",
        """SELECT toString(toUInt16(tahun)), subsektor, toString(sum(jumlah_tenaga_kerja))
           FROM silver.tenaga_kerja_ekraf_per_subsektor_nasional
           WHERE tahun IS NOT NULL AND subsektor IS NOT NULL
           GROUP BY tahun, subsektor""",
        """SELECT tahun, subsektor, toString(jumlah)
           FROM gold.mart_tenaga_kerja WHERE cakupan = 'subsektor_nasional'""",
        (0, 2),
    ),
    (
        "mart_tenaga_kerja/pelaku",
        "silver.sebaran_pelaku_ekraf_jakarta (getSebaranPelakuEkrafDki)",
        """SELECT subsektor, toString(count())
           FROM silver.sebaran_pelaku_ekraf_jakarta
           WHERE subsektor IS NOT NULL
           GROUP BY subsektor""",
        """SELECT subsektor, toString(jumlah)
           FROM gold.mart_tenaga_kerja WHERE cakupan = 'pelaku'""",
        (1,),
    ),
    # 2.1.2 Sertifikasi SDM — dulu UNION ALL + regex `AMP → DAN` di data.ts.
    (
        "mart_sertifikasi_sdm",
        "silver.tenaga_kerja_*_tersertifikasi + regex data.ts (getSertifikasi)",
        """SELECT toString(periode_data),
                  trimBoth(replaceRegexpAll(replaceRegexpAll(upper(bidang), '\\\\s+AMP\\\\s+', ' DAN '), '\\\\s+', ' ')),
                  toString(sum(jumlah_peserta))
           FROM (
             SELECT periode_data, bidang, jumlah_peserta FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi
             UNION ALL
             SELECT periode_data, bidang, jumlah_peserta FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi_tahun_2023_dan_2024
           )
           WHERE bidang IS NOT NULL
           GROUP BY 1, 2""",
        """SELECT tahun, bidang, toString(jumlah) FROM gold.mart_sertifikasi_sdm""",
        (0, 2),
    ),
    # 2.1.5 GMTI — `/v1/gmti/*` & `/v1/spasial` dulu membaca `lake.bronze_file.gmti_*`.
    (
        "mart_gmti/ibadah",
        "lake.bronze_file.gmti_ibadah (GMTI + titik spasial ibadah)",
        """SELECT id, name, jenis, tipologi, kota, kecamatan, address, lat, lon
           FROM lake.`bronze_file.gmti_ibadah`""",
        """SELECT id, nama, jenis, tipologi, kota, kecamatan, alamat, lat, lon
           FROM gold.mart_gmti WHERE kategori = 'ibadah'""",
        (7, 8),
    ),
    (
        "mart_gmti/tempat",
        "lake.bronze_file.gmti_tempat (GMTI pilar halal + titik spasial)",
        """SELECT id, name, pillar, kind, dataset, href, address, city, district, lat, lon, cert, note
           FROM lake.`bronze_file.gmti_tempat`""",
        """SELECT id, nama, pilar, jenis, dataset, href, alamat, kota, kecamatan, lat, lon, sertifikat, catatan
           FROM gold.mart_gmti WHERE kategori = 'tempat'""",
        (9, 10),
    ),
    (
        "mart_gmti_kecamatan",
        "lake.bronze_file.gmti_kecamatan (ringkasan per kecamatan)",
        """SELECT kecamatan, kota, geokey, toString(masjid), toString(mushalla), toString(total)
           FROM lake.`bronze_file.gmti_kecamatan`""",
        """SELECT kecamatan, kota, geo_key, toString(masjid), toString(mushalla), toString(total)
           FROM gold.mart_gmti_kecamatan""",
        (3, 4, 5),
    ),
    (
        "mart_gmti_tipologi",
        "lake.bronze_file.gmti_tipologi (ringkasan tipologi)",
        """SELECT tipologi, jenis, toString(count) FROM lake.`bronze_file.gmti_tipologi`""",
        """SELECT tipologi, jenis, toString(jumlah) FROM gold.mart_gmti_tipologi""",
        (2,),
    ),
    (
        "mart_gmti_capaian",
        "lake.bronze_file.gmti_capaian (teks capaian yang dikunci kontrak)",
        """SELECT nama, pemberi, tahun, tingkat, deskripsi FROM lake.`bronze_file.gmti_capaian`""",
        """SELECT nama, pemberi, tahun, tingkat, deskripsi FROM gold.mart_gmti_capaian""",
        (),
    ),
]


def main() -> int:
    detail = "--detail" in sys.argv
    ch = klien()
    hasil = [
        bandingkan(n, s, baris(ch, lama), baris(ch, baru), angka, detail)
        for n, s, lama, baru, angka in PEMERIKSAAN
    ]

    gagal = 0
    lebar = max(len(h["nama"]) for h in hasil)
    print(f"{'mart'.ljust(lebar)}  {'lama':>8}  {'baru':>8}  {'selisih':>8}")
    for h in hasil:
        tanda = "OK  " if h["selisih"] == 0 else "BEDA"
        print(f"{h['nama'].ljust(lebar)}  {h['baris_lama']:>8}  {h['baris_baru']:>8}  {h['selisih']:>8}  {tanda}")
        for c in h["contoh"]:
            print(f"    {c}")
        if h["selisih"] != 0:
            gagal += 1
    print()
    print(f"{len(hasil)} pemeriksaan, {gagal} selisih bukan nol")
    return 0 if gagal == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
