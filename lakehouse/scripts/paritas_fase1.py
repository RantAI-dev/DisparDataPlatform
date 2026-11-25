"""Paritas Fase 1: angka `gold.mart_*` baru vs sumber yang tayang sekarang.

Skrip ini menjawab satu pertanyaan: kalau konsumen dipindah ke `gold.mart_*`,
apakah angkanya berubah? Setiap pemeriksaan mengambil dua himpunan baris yang
BENTUKNYA SAMA — satu dari sumber lama (serving/silver/bronze/berkas TS statis),
satu dari mart baru — lalu membandingkannya sebagai multiset. Selisih harus 0;
perbedaan yang memang perbaikan (mis. duplikat dihapus) harus dilaporkan
terpisah, bukan disembunyikan.

Kolom angka dinormalkan dulu (`0`/`0.0`/`9`/`9.0` dianggap sama) supaya yang
dibandingkan nilai, bukan format `toString` ClickHouse.

Kredensial dibaca dari env CH_URL/CH_USER/CH_PASSWORD (akun `dispar`) dan TIDAK
pernah dicetak. Berkas TS statis dibaca dari working tree; bila sudah dihapus
(seperti di Fase 1.5) dibaca dari git (`HEAD`/`origin/main`).

    uv run --with clickhouse-connect python lakehouse/scripts/paritas_fase1.py [--detail]

Kode keluar 0 = semua selisih 0.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

import clickhouse_connect

ROOT = Path(__file__).resolve().parents[2]
TS_PDRB = "platform-v2/lib/dashboard/pdrb-ekraf.ts"
TS_DATA = "platform-v2/lib/dashboard/data.ts"


def klien():
    url = urlparse(os.environ.get("CH_URL", "http://lake-clickhouse:8123"))
    return clickhouse_connect.get_client(
        host=url.hostname or "lake-clickhouse",
        port=url.port or 8123,
        username=os.environ.get("CH_USER", "dispar"),
        password=os.environ.get("CH_PASSWORD", ""),
    )


def baris(ch, sql: str) -> list[tuple]:
    return [tuple("" if v is None else str(v) for v in r) for r in ch.query(sql).result_rows]


def _angka(teks: str) -> str:
    """Normalisasi kolom angka: '9', '9.0', '9.000' → '9.000000'."""
    try:
        return f"{float(teks):.6f}"
    except (TypeError, ValueError):
        return teks


def normalkan(rows: list[tuple], kolom_angka: tuple[int, ...]) -> list[tuple]:
    return [
        tuple(_angka(v) if i in kolom_angka else v for i, v in enumerate(r))
        for r in rows
    ]


def bandingkan(
    nama: str,
    sumber: str,
    kiri: list[tuple],
    kanan: list[tuple],
    kolom_angka: tuple[int, ...] = (),
    detail: bool = False,
) -> dict:
    """Bandingkan dua multiset baris. Kembalikan ringkasan + contoh selisih."""
    kiri = normalkan(kiri, kolom_angka)
    kanan = normalkan(kanan, kolom_angka)
    sisa_kiri = Counter(kiri) - Counter(kanan)
    sisa_kanan = Counter(kanan) - Counter(kiri)
    selisih = sum(sisa_kiri.values()) + sum(sisa_kanan.values())
    hasil = {
        "nama": nama,
        "sumber": sumber,
        "baris_lama": len(kiri),
        "baris_baru": len(kanan),
        "selisih": selisih,
        "contoh": [],
    }
    if selisih and detail:
        hasil["contoh"] = [f"lama saja: {r}" for r in list(sisa_kiri)[:3]]
        hasil["contoh"] += [f"baru saja: {r}" for r in list(sisa_kanan)[:3]]
    return hasil


# ── Pemeriksaan ─────────────────────────────────────────────────────────────
# (nama, keterangan sumber lama, SQL lama, SQL baru, indeks kolom angka)

WISMAN_KOLOM = "kode_negara, negara, kawasan, tahun, bulan_no, bulan, pintu_masuk, jumlah"

PEMERIKSAAN: list[tuple[str, str, str, str, tuple[int, ...]]] = [
    (
        "mart_wisman",
        "serving.mart_wisman (dibaca getWisman di data.ts)",
        f"SELECT {WISMAN_KOLOM} FROM serving.mart_wisman",
        f"SELECT {WISMAN_KOLOM} FROM gold.mart_wisman",
        (3, 4, 7),
    ),
    (
        "mart_wisman/target di baris",
        "lake.bronze_file.target_wisman (target_tahunan per baris)",
        """SELECT toString(toUInt16(w.tahun)), toString(t.target_wisman)
           FROM serving.mart_wisman AS w
           INNER JOIN lake.`bronze_file.target_wisman` AS t ON toUInt16(t.tahun) = w.tahun
           GROUP BY w.tahun, t.target_wisman""",
        """SELECT toString(tahun), toString(any(target_tahunan))
           FROM gold.mart_wisman WHERE target_tahunan > 0 GROUP BY tahun""",
        (0, 1),
    ),
    (
        "mart_wisman_pintu/semesteran",
        "silver.jumlah_wisatawan (getWisman().pintu)",
        """SELECT toString(toYear(periode_data)), toString(semester), pintu_masuk, toString(sum(jumlah))
           FROM silver.jumlah_wisatawan
           WHERE periode_data IS NOT NULL AND toYear(periode_data) >= 2024
           GROUP BY 1, 2, 3""",
        """SELECT toString(tahun), toString(semester), pintu_masuk, toString(sum(jumlah))
           FROM gold.mart_wisman_pintu
           WHERE granularitas = 'semesteran' AND tahun >= 2024
           GROUP BY 1, 2, 3""",
        (0, 1, 3),
    ),
    (
        "mart_wisman_pintu/bulanan",
        "silver.wisman_per_pintu_masuk_bulanan_bps (getPintuBulanan)",
        """SELECT formatDateTime(periode, '%Y-%m'), pintu_masuk, toString(sum(jumlah_kunjungan))
           FROM silver.wisman_per_pintu_masuk_bulanan_bps
           WHERE periode IS NOT NULL
           GROUP BY 1, 2""",
        """SELECT concat(toString(tahun), '-', leftPad(toString(bulan_no), 2, '0')), pintu_masuk,
                  toString(sum(jumlah))
           FROM gold.mart_wisman_pintu
           WHERE granularitas = 'bulanan'
           GROUP BY 1, 2""",
        (2,),
    ),
    (
        "mart_wisnus",
        "silver.wisnus_perjalanan_per_kota_tujuan (getWisnusKotaTujuan)",
        """SELECT formatDateTime(periode, '%Y-%m'), kota_tujuan, toString(sum(jumlah_perjalanan))
           FROM silver.wisnus_perjalanan_per_kota_tujuan
           WHERE periode IS NOT NULL AND kota_tujuan IS NOT NULL
           GROUP BY 1, 2""",
        """SELECT periode, kota, toString(sum(jumlah)) FROM gold.mart_wisnus GROUP BY 1, 2""",
        (2,),
    ),
    (
        "mart_kunjungan_dtw",
        "silver.jumlah_kunjungan_wisatawan_ke_obyek_wisata... (getKunjunganDestinasi)",
        """SELECT formatDateTime(periode_data, '%Y-%m'), obyek_wisata, jenis_wisatawan,
                  if(count(jumlah_kunjungan) = 0, NULL, toString(sum(jumlah_kunjungan)))
           FROM silver.jumlah_kunjungan_wisatawan_ke_obyek_wisata_menurut_lokasi_di_provinsi_dki_jakarta
           WHERE periode_data IS NOT NULL AND obyek_wisata IS NOT NULL AND jenis_wisatawan IS NOT NULL
           GROUP BY 1, 2, 3""",
        """SELECT periode, destinasi, jenis_asli, if(count(jumlah) = 0, NULL, toString(sum(jumlah)))
           FROM gold.mart_kunjungan_dtw
           GROUP BY 1, 2, 3""",
        (3,),
    ),
    (
        "mart_pdrb_ekraf/makro",
        "lake.bronze_file.pdrb_ekraf_makro (dibaca data-api pdrb-ekraf/makro)",
        """SELECT periode, toString(adhb_ekraf), toString(adhb_dki), toString(kontribusi),
                  toString(adhk_ekraf), toString(tumbuh_ekraf), toString(tumbuh_non_ekraf),
                  toString(tumbuh_dki)
           FROM lake.`bronze_file.pdrb_ekraf_makro`""",
        """SELECT periode, toString(adhb), toString(adhb_dki), toString(kontribusi),
                  toString(adhk), toString(tumbuh), toString(tumbuh_non_ekraf), toString(tumbuh_dki)
           FROM gold.mart_pdrb_ekraf WHERE cakupan = 'makro'""",
        (1, 2, 3, 4, 5, 6, 7),
    ),
    (
        "mart_pdrb_ekraf/subsektor",
        "lake.bronze_file.pdrb_ekraf_subsektor (dibaca data-api sebaran & pertumbuhan)",
        """SELECT periode, subsektor, toString(adhb), toString(adhk), toString(tumbuh)
           FROM lake.`bronze_file.pdrb_ekraf_subsektor`""",
        """SELECT periode, subsektor, toString(adhb), toString(adhk), toString(tumbuh)
           FROM gold.mart_pdrb_ekraf WHERE cakupan = 'subsektor'""",
        (2, 3, 4),
    ),
    (
        "mart_pdrb_ekraf/target",
        "lake.bronze_file.target_kontribusi_ekraf_rpjmd",
        """SELECT toString(toUInt16(tahun)), toString(target_kontribusi_persen)
           FROM lake.`bronze_file.target_kontribusi_ekraf_rpjmd`""",
        """SELECT periode, toString(target_kontribusi_persen)
           FROM gold.mart_pdrb_ekraf WHERE cakupan = 'target'""",
        (1,),
    ),
    (
        "mart_target_rpjmd/wisman",
        "lake.bronze_file.target_wisman (pengganti konstanta TARGET_WISMAN)",
        """SELECT toString(toUInt16(tahun)), toString(target_wisman)
           FROM lake.`bronze_file.target_wisman`""",
        """SELECT tahun, toString(target)
           FROM gold.mart_target_rpjmd WHERE indikator = 'wisman'""",
        (0, 1),
    ),
    (
        "mart_target_rpjmd/kontribusi",
        "lake.bronze_file.target_kontribusi_ekraf_rpjmd",
        """SELECT toString(toUInt16(tahun)), toString(target_kontribusi_persen)
           FROM lake.`bronze_file.target_kontribusi_ekraf_rpjmd`""",
        """SELECT tahun, toString(target)
           FROM gold.mart_target_rpjmd WHERE indikator = 'kontribusi_ekraf'""",
        (0, 1),
    ),
]


def _ts_stat(path: str, wajib: str | None = None) -> str | None:
    """Isi berkas TS statis: working tree → HEAD → origin/main.

    `wajib` = nama ekspor yang harus ada di isi berkas. Dipakai untuk berkas yang
    sebagian isinya sudah dihapus di HEAD (mis. konstanta `TARGET_WISMAN`):
    pembandingnya diambil dari revisi terakhir yang masih memuatnya.
    """
    kandidat: list[str | None] = []
    lokal = ROOT / path
    if lokal.is_file():
        kandidat.append(lokal.read_text(encoding="utf-8"))
    for ref in ("HEAD", "origin/main"):
        r = subprocess.run(
            ["git", "-C", str(ROOT), "show", f"{ref}:{path}"], capture_output=True, text=True, check=False
        )
        kandidat.append(r.stdout if r.returncode == 0 else None)
    for teks in kandidat:
        if not teks:
            continue
        if wajib is None or f"export const {wajib}" in teks:
            return teks
    return None


def _json_dari_ts(teks: str, nama: str):
    """Ambil nilai JSON di `export const <nama>[...] = ... as const;`."""
    m = re.search(rf"export const {nama}\b[^=]*= (.*?);\n", teks, re.DOTALL)
    if not m:
        return None
    body = re.sub(r"\s*as const$", "", m.group(1).strip())
    # TS membolehkan koma di akhir (trailing comma); JSON tidak.
    body = re.sub(r",(\s*[}\]])", r"\1", body)
    return json.loads(body)


def paritas_ts(ch, detail: bool) -> list[dict]:
    """Bandingkan mart PDRB & target dengan berkas TS statis yang dipensiunkan.

    Ini pemeriksaan yang paling relevan untuk halaman /dashboard/pdrb-ekraf dan
    KPI wisman: setelah berkas/hardcode dihapus, angka mart-lah yang tampil, dan
    harus sama persis dengan angka yang tampil hari ini.
    """
    hasil = []
    teks = _ts_stat(TS_PDRB, wajib="PDRB_MAKRO")
    if teks is None:
        hasil.append({"nama": "pdrb-ekraf.ts statis", "sumber": "berkas tidak ditemukan", "baris_lama": 0,
                      "baris_baru": 0, "selisih": -1, "contoh": ["tidak dapat membaca berkas TS"]})
    else:
        makro = _json_dari_ts(teks, "PDRB_MAKRO")
        subsektor = _json_dari_ts(teks, "PDRB_SUBSEKTOR")
        target = _json_dari_ts(teks, "TARGET_KONTRIBUSI_RPJMD")
        periode = _json_dari_ts(teks, "PDRB_SUB_PERIODE") or []

        # PDRB_MAKRO: {periode[], adhbEkraf[], adhbDki[], kontribusi[], adhkEkraf[], ...}
        kiri = [
            (
                p,
                str(makro["adhbEkraf"][i]),
                str(makro["adhbDki"][i]),
                str(makro["kontribusi"][i]),
                str(makro["adhkEkraf"][i]),
                str(makro["tumbuhEkraf"][i]),
                str(makro["tumbuhNonEkraf"][i]),
                str(makro["tumbuhDki"][i]),
            )
            for i, p in enumerate(makro["periode"])
        ]
        kanan = baris(
            ch,
            """SELECT periode, toString(adhb), toString(adhb_dki), toString(kontribusi),
                      toString(adhk), toString(tumbuh), toString(tumbuh_non_ekraf), toString(tumbuh_dki)
               FROM gold.mart_pdrb_ekraf WHERE cakupan = 'makro'""",
        )
        hasil.append(bandingkan("PDRB_MAKRO (TS) vs mart", TS_PDRB, kiri, kanan, (1, 2, 3, 4, 5, 6, 7), detail))

        # PDRB_SUBSEKTOR: [{nama, adhb[], adhk[], tumbuh[]}] × PDRB_SUB_PERIODE
        kiri = [
            (p, s["nama"], str(s["adhb"][j]), str(s["adhk"][j]), str(s["tumbuh"][j]))
            for s in subsektor
            for j, p in enumerate(periode)
        ]
        kanan = baris(
            ch,
            """SELECT periode, subsektor, toString(adhb), toString(adhk), toString(tumbuh)
               FROM gold.mart_pdrb_ekraf WHERE cakupan = 'subsektor'""",
        )
        hasil.append(bandingkan("PDRB_SUBSEKTOR (TS) vs mart", TS_PDRB, kiri, kanan, (2, 3, 4), detail))

        # TARGET_KONTRIBUSI_RPJMD
        kiri = [(str(k), str(v)) for k, v in target.items()]
        kanan = baris(
            ch,
            """SELECT tahun, toString(target) FROM gold.mart_target_rpjmd
               WHERE indikator = 'kontribusi_ekraf'""",
        )
        hasil.append(bandingkan("TARGET_KONTRIBUSI_RPJMD (TS) vs mart", TS_PDRB, kiri, kanan, (0, 1), detail))

    # TARGET_WISMAN (hardcode di data.ts) → gold.mart_target_rpjmd
    teks_data = _ts_stat(TS_DATA, wajib="TARGET_WISMAN")
    target_wisman = _json_dari_ts(teks_data, "TARGET_WISMAN") if teks_data else None
    if target_wisman is None:
        hasil.append({"nama": "TARGET_WISMAN (TS)", "sumber": TS_DATA, "baris_lama": 0, "baris_baru": 0,
                      "selisih": -1, "contoh": ["konstanta TARGET_WISMAN tidak ditemukan"]})
    else:
        kiri = [(str(k), str(v)) for k, v in target_wisman.items()]
        kanan = baris(ch, """SELECT tahun, toString(target) FROM gold.mart_target_rpjmd WHERE indikator = 'wisman'""")
        hasil.append(bandingkan("TARGET_WISMAN (TS) vs mart", TS_DATA, kiri, kanan, (0, 1), detail))
    return hasil


def main() -> int:
    detail = "--detail" in sys.argv
    ch = klien()
    hasil = [
        bandingkan(n, s, baris(ch, lama), baris(ch, baru), angka, detail)
        for n, s, lama, baru, angka in PEMERIKSAAN
    ]
    hasil += paritas_ts(ch, detail)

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
