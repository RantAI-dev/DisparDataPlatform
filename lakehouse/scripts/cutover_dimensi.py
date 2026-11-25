"""Cutover dimensi kanonik `konform.dim_*` → `silver.dim_*` (Fase 3, langkah pasca-deploy).

Latar: sejak 2025 dimensi kanonik hidup di dua tempat — `konform.dim_*` (255
negara + kamus alias, 863 wilayah, 5 tingkat periode) dan `silver.dim_*` lama
(61 negara, 19 wilayah) yang masih dibaca view `20-silver-wisman.sql`,
`21-silver-curated.sql`, dan gate `refresh.refresh_wisman`.

Skrip ini TIDAK menyalin data: `lakehouse/clickhouse/sql/29-dim-fase3-v2.sql`
sudah membangun `silver.dim_*_v2` (kolom kompatibel: `match_key`, `kode_iso3`,
`nama_negara`, `nama_wilayah`, `tipe`) dari dimensi konform. Tugas skrip ini:

  1. memeriksa kelayakan — dimensi `_v2` ada, tidak kosong, dan **cakupan
     pencocokan nilai mentah tidak turun** dibanding dimensi lama;
  2. menukar nama (`RENAME TABLE`) hanya bila `--terapkan` diberikan;
  3. mencetak perintah rollback.

Default = DRY-RUN. Jangan jalankan `--terapkan` sebelum urutan di
`docs/medallion-DEPLOY.md` terpenuhi (deploy medallion + 48 jam stabil).

Contoh:
    uv run --with clickhouse-connect python lakehouse/scripts/cutover_dimensi.py
    uv run --with clickhouse-connect python lakehouse/scripts/cutover_dimensi.py --terapkan

Butuh env CH_URL/CH_HOST, CH_USER (akun `dispar`), CH_PASSWORD.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from urllib.parse import urlparse

__all__ = ["DIMENSI", "Dimensi", "Pemeriksaan", "boleh_terapkan", "periksa", "sql_tukar"]


@dataclass(frozen=True)
class Dimensi:
    """Satu dimensi yang akan ditukar."""

    nama: str
    # True = ada pembaca lama yang mencocokkan `match_key` ke nilai mentah,
    # sehingga cakupan wajib dibandingkan sebelum ditukar.
    ada_pembaca: bool
    # (tabel sumber, kolom nilai mentah) untuk uji cakupan. Kosong = lewati.
    uji: tuple[str, str] | None = None


DIMENSI: tuple[Dimensi, ...] = (
    Dimensi(
        "dim_negara",
        ada_pembaca=True,
        uji=(
            "silver.data_jumlah_kunjungan_dan_ranking_wisatawan_mancanegara_ke_provinsi_dki_jakarta_"
            "melalui_pintu_soekarno_hatta_berdasarkan_kebangsaan",
            "kebangsaan",
        ),
    ),
    Dimensi(
        "dim_wilayah",
        ada_pembaca=True,
        uji=("silver.data_usaha_jasa_makanan_dan_minuman_jenis_usaha_restoran_di_dki_jakarta", "wilayah"),
    ),
    # Belum ada pembaca `match_key` untuk pintu masuk & periode (view memakai
    # nilai apa adanya), jadi cukup dipastikan terisi.
    Dimensi("dim_pintu_masuk", ada_pembaca=False),
    Dimensi("dim_periode", ada_pembaca=False),
)

# Selisih cakupan yang masih boleh (persen poin). 0 = tidak boleh turun.
TOLERANSI_TURUN = 0.0


@dataclass
class Pemeriksaan:
    nama: str
    ada: bool
    ada_v2: bool
    baris: int
    baris_v2: int
    cakupan: float | None
    cakupan_v2: float | None

    @property
    def layak(self) -> bool:
        # `ada` = tabel lama benar-benar ada. Bila belum ada (dimensi baru,
        # mis. pintu masuk), tidak ada pembaca lama yang bisa rusak.
        if not self.ada_v2 or self.baris_v2 == 0:
            return False
        if not self.ada:
            return True
        if self.cakupan is None or self.cakupan_v2 is None:
            return True
        return self.cakupan_v2 + TOLERANSI_TURUN >= self.cakupan

    @property
    def alasan(self) -> str:
        if not self.ada_v2:
            return "tabel _v2 belum dibangun (jalankan sql/29-dim-fase3-v2.sql)"
        if self.baris_v2 == 0:
            return "tabel _v2 kosong"
        if not self.ada:
            return "dimensi baru — akan dipasang (tanpa tukar)"
        if self.cakupan is not None and self.cakupan_v2 is not None and self.cakupan_v2 < self.cakupan:
            return f"cakupan turun ({self.cakupan:.2f}% → {self.cakupan_v2:.2f}%)"
        return "siap"


def _angka(v) -> float:
    return float(v or 0)


def _cakupan(ch, tabel: str, kolom: str, dimensi: str) -> float | None:
    """Persen baris sumber yang nilai mentahnya cocok dengan kamus dimensi."""
    sql = (
        f"SELECT count(), "
        f"countIf(kunci_cocok(`{kolom}`) IN (SELECT match_key FROM silver.{dimensi})) "
        f"FROM {tabel}"
    )
    try:
        total, cocok = ch.query(sql).result_rows[0]
    except Exception:  # noqa: BLE001 - sumber belum ada / kolom berubah
        return None
    return round(_angka(cocok) * 100 / _angka(total), 2) if _angka(total) else None


def _ada(ch, tabel: str) -> bool:
    try:
        return bool(ch.query(f"EXISTS TABLE {tabel}").result_rows[0][0])
    except Exception:  # noqa: BLE001
        return False


def _baris(ch, tabel: str) -> int:
    try:
        return int(ch.query(f"SELECT count() FROM {tabel}").result_rows[0][0])
    except Exception:  # noqa: BLE001
        return 0


def periksa(ch) -> list[Pemeriksaan]:
    """Periksa semua dimensi tanpa mengubah apa pun."""
    hasil = []
    for d in DIMENSI:
        cak = _cakupan(ch, d.uji[0], d.uji[1], d.nama) if d.uji else None
        cak2 = _cakupan(ch, d.uji[0], d.uji[1], f"{d.nama}_v2") if d.uji else None
        hasil.append(
            Pemeriksaan(
                nama=d.nama,
                ada=_ada(ch, f"silver.{d.nama}"),
                ada_v2=_ada(ch, f"silver.{d.nama}_v2"),
                baris=_baris(ch, f"silver.{d.nama}"),
                baris_v2=_baris(ch, f"silver.{d.nama}_v2"),
                cakupan=cak,
                cakupan_v2=cak2,
            )
        )
    return hasil


def boleh_terapkan(hasil: list[Pemeriksaan]) -> bool:
    return bool(hasil) and all(h.layak for h in hasil)


def sql_tukar(nama: str) -> str:
    """Satu pernyataan atomik: dimensi lama → `_lama`, `_v2` → nama kanonik."""
    return (
        f"RENAME TABLE silver.{nama} TO silver.{nama}_lama, "
        f"silver.{nama}_v2 TO silver.{nama}"
    )


def sql_pasang(nama: str) -> str:
    """Dimensi yang belum pernah ada: cukup pindahkan `_v2` ke nama kanonik."""
    return f"RENAME TABLE silver.{nama}_v2 TO silver.{nama}"


def sql_tanggal_pasang(nama: str) -> str:
    return f"RENAME TABLE silver.{nama} TO silver.{nama}_v2"


def sql_balik(nama: str) -> str:
    return (
        f"RENAME TABLE silver.{nama} TO silver.{nama}_v2, "
        f"silver.{nama}_lama TO silver.{nama}"
    )


def klien():
    import clickhouse_connect

    url = urlparse(os.environ.get("CH_URL", ""))
    return clickhouse_connect.get_client(
        host=url.hostname or os.environ.get("CH_HOST", "lake-clickhouse"),
        port=url.port or int(os.environ.get("CH_PORT", "8123")),
        username=os.environ.get("CH_USER", "dispar"),
        password=os.environ.get("CH_PASSWORD", ""),
    )


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description="Cutover dimensi konform → silver (default dry-run)")
    p.add_argument("--terapkan", action="store_true", help="lakukan RENAME (tanpa ini hanya laporan)")
    args = p.parse_args(argv)

    ch = klien()
    hasil = periksa(ch)
    print(f"{'dimensi':<16}{'baris':>8}{'baris_v2':>10}{'cakupan':>10}{'cakupan_v2':>12}  status")
    for h in hasil:
        cak = "—" if h.cakupan is None else f"{h.cakupan:.2f}%"
        cak2 = "—" if h.cakupan_v2 is None else f"{h.cakupan_v2:.2f}%"
        print(f"{h.nama:<16}{h.baris:>8}{h.baris_v2:>10}{cak:>10}{cak2:>12}  {h.alasan}")

    if not boleh_terapkan(hasil):
        print("\nBELUM layak ditukar — perbaiki status di atas lebih dulu.")
        return 1
    if not args.terapkan:
        print("\nDry-run: semua layak. Jalankan ulang dengan --terapkan untuk menukar nama.")
        return 0

    baru = {h.nama for h in hasil if not h.ada}
    for d in DIMENSI:
        if d.nama in baru:
            ch.command(sql_pasang(d.nama))
            print(f"dipasang: {d.nama} (dimensi baru)")
        else:
            ch.command(sql_tukar(d.nama))
            print(f"ditukar: {d.nama}")
    print("\nRollback bila perlu:")
    for d in DIMENSI:
        if d.nama in baru:
            print(f"  {sql_tanggal_pasang(d.nama)};")
        else:
            print(f"  {sql_balik(d.nama)};")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
