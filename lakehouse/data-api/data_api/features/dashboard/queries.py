"""SQL fitur dashboard — disalin apa adanya dari platform-v2 `lib/dashboard/data.ts` @ 6b858eb
(inventaris B §1.1–1.7), termasuk `avg(rata_rata)` (Q2). Angka di-`toString()` di SQL lalu diubah
ke angka di `service.py`, sama dengan Next.js.

Sejak Fase 1 Medallion (2026-11-25) sumbernya `gold.mart_*`, bukan `serving.*`, view `silver`
mentah, atau berkas Bronze: PDRB & target RPJMD pindah ke `gold.mart_pdrb_ekraf` dan
`gold.mart_target_rpjmd` (pengganti konstanta `lib/dashboard/pdrb-ekraf.ts` dan `TARGET_WISMAN`).
Baris yang dikembalikan tetap berbentuk sama — `queries.pdrb()` hanya memetakan nama kolom —
supaya `service.py` dan kontrak `openapi.yaml` tidak berubah (respons byte-sama).
"""

from __future__ import annotations

from typing import Any

from data_api.shared import queries as sq
from data_api.shared.konteks import Konteks

Baris = list[dict[str, Any]]


def wisman_bulanan(k: Konteks) -> Baris:
    return k.q(
        """SELECT concat(toString(w.tahun), '-', leftPad(toString(w.bulan_no), 2, '0')) AS periode,
                toString(w.tahun) AS tahun,
                toString(w.bulan_no) AS bulan,
                toString(sum(w.jumlah)) AS jumlah
         FROM gold.mart_wisman w
         WHERE w.tahun >= 2024
         GROUP BY periode, tahun, bulan ORDER BY periode"""
    )


def wisman_negara(k: Konteks) -> Baris:
    return k.q(
        """SELECT concat(toString(w.tahun), '-', leftPad(toString(w.bulan_no), 2, '0')) AS periode, w.negara AS negara,
                toString(sum(w.jumlah)) AS jumlah
         FROM gold.mart_wisman w
         WHERE w.tahun >= 2024
         GROUP BY periode, negara ORDER BY periode"""
    )


def wisman_pintu(k: Konteks) -> Baris:
    return k.q(
        """SELECT toString(tahun) AS tahun, toString(semester) AS semester,
                pintu_masuk AS pintu, toString(sum(jumlah)) AS jumlah
         FROM gold.mart_wisman_pintu
         WHERE granularitas = 'semesteran' AND tahun >= 2024
         GROUP BY tahun, semester, pintu ORDER BY tahun, semester"""
    )


def lama_menginap(k: Konteks) -> Baris:
    return k.q(
        """SELECT formatDateTime(periode_data, '%Y-%m') AS periode, jenis_hotel, jenis_tamu,
              toString(avg(rata_rata)) AS rata
       FROM silver.data_rata_rata_lama_menginap_wisatawan_mancanegara_dan_wisatawan_nusantara_pada_hotel_berbintang_di_provinsi_dki_jakarta
       WHERE periode_data IS NOT NULL AND rata_rata IS NOT NULL
       GROUP BY periode, jenis_hotel, jenis_tamu ORDER BY periode"""
    )


def sertifikasi(k: Konteks) -> Baris:
    return k.q(
        """SELECT toString(periode_data) AS tahun,
              trimBoth(replaceRegexpAll(replaceRegexpAll(upper(bidang), '\\\\s+AMP\\\\s+', ' DAN '), '\\\\s+', ' ')) AS bidang,
              toString(sum(jumlah_peserta)) AS jumlah
       FROM (
         SELECT periode_data, bidang, jumlah_peserta FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi
         UNION ALL
         SELECT periode_data, bidang, jumlah_peserta FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi_tahun_2023_dan_2024
       )
       WHERE bidang IS NOT NULL
       GROUP BY tahun, bidang ORDER BY tahun"""
    )


def wisnus_kota(k: Konteks) -> Baris:
    return k.q(
        """SELECT periode, kota, toString(sum(jumlah)) AS jumlah
       FROM gold.mart_wisnus
       GROUP BY periode, kota ORDER BY periode, kota"""
    )


def kunjungan_destinasi(k: Konteks) -> Baris:
    # sum() mengabaikan NULL dan memberi 0; NULL dipertahankan bila tak satu pun nilai dilaporkan.
    return k.q(
        """SELECT periode, destinasi, jenis_asli AS jenis,
              if(count(jumlah) = 0, NULL, toString(sum(jumlah))) AS jumlah
       FROM gold.mart_kunjungan_dtw
       GROUP BY periode, destinasi, jenis ORDER BY periode, destinasi"""
    )


def pintu_bulanan(k: Konteks) -> Baris:
    return k.q(
        """SELECT concat(toString(tahun), '-', leftPad(toString(bulan_no), 2, '0')) AS periode,
              pintu_masuk AS pintu, toString(sum(jumlah)) AS jumlah
       FROM gold.mart_wisman_pintu
       WHERE granularitas = 'bulanan'
       GROUP BY periode, pintu ORDER BY periode"""
    )


def tk_dki(k: Konteks) -> Baris:
    return k.q(
        """SELECT toString(toUInt16(tahun)) AS tahun,
                toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Total')) AS total,
                toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Laki-laki')) AS laki,
                toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Perempuan')) AS perempuan,
                toString(sumIf(jumlah_tenaga_kerja, jenis_kelamin = 'Total')) AS nasional
         FROM silver.tenaga_kerja_ekraf_per_provinsi
         WHERE tahun IS NOT NULL
         GROUP BY tahun ORDER BY tahun"""
    )


def tk_subsektor(k: Konteks) -> Baris:
    return k.q(
        """SELECT toString(toUInt16(tahun)) AS tahun, subsektor, toString(sum(jumlah_tenaga_kerja)) AS jumlah
         FROM silver.tenaga_kerja_ekraf_per_subsektor_nasional
         WHERE tahun IS NOT NULL AND subsektor IS NOT NULL
         GROUP BY tahun, subsektor ORDER BY tahun"""
    )


def sebaran_pelaku_dki(k: Konteks) -> Baris:
    return k.q(
        """SELECT subsektor, toString(count()) AS jumlah
         FROM silver.sebaran_pelaku_ekraf_jakarta
         WHERE subsektor IS NOT NULL
         GROUP BY subsektor ORDER BY count() DESC"""
    )


# PDRB/target: satu mart Gold per kebutuhan. Kunci `tabel` sengaja dipertahankan
# supaya `service.Muat.pdrb()` dan uji palsu tidak perlu tahu bentuk SQL-nya.
PDRB_GOLD: dict[str, str] = {
    "target_wisman": """SELECT tahun, toString(target) AS target_wisman
       FROM gold.mart_target_rpjmd WHERE indikator = 'wisman' ORDER BY tahun""",
    "target_kontribusi_ekraf_rpjmd": """SELECT tahun, toString(target) AS target_kontribusi_persen
       FROM gold.mart_target_rpjmd WHERE indikator = 'kontribusi_ekraf' ORDER BY tahun""",
    "pdrb_ekraf_makro": """SELECT periode, toString(adhb) AS adhb_ekraf, toString(adhb_dki) AS adhb_dki,
              toString(kontribusi) AS kontribusi, toString(adhk) AS adhk_ekraf,
              toString(tumbuh) AS tumbuh_ekraf, toString(tumbuh_non_ekraf) AS tumbuh_non_ekraf,
              toString(tumbuh_dki) AS tumbuh_dki
       FROM gold.mart_pdrb_ekraf WHERE cakupan = 'makro' ORDER BY periode""",
    "pdrb_ekraf_subsektor": """SELECT periode, subsektor, toString(adhb) AS adhb, toString(adhk) AS adhk,
              toString(tumbuh) AS tumbuh
       FROM gold.mart_pdrb_ekraf WHERE cakupan = 'subsektor' ORDER BY periode, urut""",
}


def pdrb(k: Konteks, tabel: str) -> Baris:
    """PDRB & target RPJMD dari Gold (`gold.mart_pdrb_ekraf`, `gold.mart_target_rpjmd`).

    `tabel` = kunci `PDRB_GOLD` (`target_wisman`, `target_kontribusi_ekraf_rpjmd`,
    `pdrb_ekraf_makro`, `pdrb_ekraf_subsektor`). Nama kunci dipertahankan demi
    kompatibilitas pemanggil; isinya bukan lagi berkas Bronze.
    """
    sql = PDRB_GOLD.get(tabel)
    if sql is None:
        raise KeyError(f"tabel PDRB tak dikenal: {tabel!r}")
    return k.q(sql)
