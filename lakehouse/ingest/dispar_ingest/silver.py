"""Pembangkit lapisan Silver otomatis.

Untuk setiap tabel Bronze, sampel nilai tiap kolom, tebak tipe (angka / tanggal
/ teks) berdasarkan tingkat keberhasilan konversi, lalu hasilkan view ClickHouse
yang bertipe.

Sejak Fase 3 Medallion, hasilnya ditulis ke DUA database:

    silver_sdi.<tabel>   — rumah baru view SDI 1:1 (dibaca explorer /sdi & export)
    silver.<tabel>       — salinan transisi, dibuang setelah konsumen lain pindah

Barisnya sama persis; bedanya hanya kolom `id` SDI: di `silver_sdi` kolom itu
DIPERTAHANKAN (masih bermakna untuk penelusuran baris), sedangkan `silver.*`
transisi tetap membuangnya supaya pembaca tayang tidak berubah perilaku.

Prinsip yang menjaga kejujuran data (spec §9): kolom hanya dipromosikan ke
angka/tanggal bila >= AMBANG_TIPE (95%) nilai non-kosongnya bisa dikonversi.
Di bawah itu kolom tetap String — lebih baik mentah daripada salah diam-diam.
Setiap keputusan dicatat ke tabel _silver_meta.kolom_tipe untuk audit.

Silver = VIEW, bukan tabel: transformasinya murni dan Bronze sudah jadi salinan
tetap, jadi tidak ada gunanya menggandakan data. Gold yang nanti dimaterialisasi.
"""

from __future__ import annotations

import os
import re
import sys

import clickhouse_connect

AMBANG_TIPE = float(os.environ.get("AMBANG_TIPE", "0.95"))
SAMPEL = int(os.environ.get("SAMPEL", "2000"))

# Database rumah baru view SDI (Fase 3) dan database transisi lama.
DB_SDI = os.environ.get("CH_DB_SDI", "silver_sdi")
DB_LAMA = os.environ.get("CH_DB_SILVER_LAMA", "silver")
# Selama transisi pipeline menulis keduanya (pembaca tayang masih `silver.*`).
# `CH_TULIS_SILVER_LAMA=0` dipakai saat menyiapkan `silver_sdi` SEBELUM deploy,
# supaya view `silver.*` yang sedang dibaca produksi tidak disentuh sama sekali.
TULIS_LAMA = os.environ.get("CH_TULIS_SILVER_LAMA", "1") != "0"

# Kolom internal SDI yang tidak bermakna bagi pengguna akhir — disembunyikan di
# Silver (tetap ada di Bronze). Kolom audit _* dipertahankan.
KOLOM_BUANG = {
    "id", "user_id", "uid_upload", "batch_upload", "created_at", "updated_at",
    "tanggal_upload", "tanggal_update", "jadwal_rilis", "kode_provinsi",
    "kode_kabupaten_kota",
}

# Di `silver_sdi` hanya `id` yang dipertahankan: ia satu-satunya kolom buangan
# yang masih menunjuk baris sumber (dipakai penelusuran/audit), sementara kolom
# teknis unggahan SDI lain tetap tidak berguna bagi pembaca.
KOLOM_BUANG_SDI = KOLOM_BUANG - {"id"}

AUDIT = ("_ingested_at", "_source_url", "_batch_id", "_row_hash", "_tenant")

# Kolom kode yang isinya kebetulan angka tetapi bukan besaran: tetap teks (varchar),
# supaya tidak bisa dijumlah/dirata-rata dan nol di depan (KBLI 01111, NIB 0230010120158)
# tidak hilang. NIB juga kadang berisi nomor izin lama (TDUP/TDP) yang bukan angka.
KOLOM_TEKS = {"kbli", "nib"}

# Kolom lintang/bujur: titik selalu desimal (koordinat_id). angka_id akan membaca
# '-6.033' sebagai -6033 karena polanya sama dengan ribuan format Indonesia.
KOLOM_KOORDINAT = {"lat", "lon", "lng", "latitude", "longitude"}


def client():
    return clickhouse_connect.get_client(
        host=os.environ.get("CH_HOST", "lake-clickhouse"),
        port=int(os.environ.get("CH_PORT", "8123")),
        username=os.environ.get("CH_USER", "dispar"),
        password=os.environ.get("CH_PASSWORD", "disparch"),
    )


def bronze_tables(ch, db_katalog="lake") -> list[tuple[str, str, str]]:
    """(namespace, tabel, nama_iceberg) untuk tiap tabel Bronze."""
    out = []
    for (nama,) in ch.query(f"SHOW TABLES FROM {db_katalog}").result_rows:
        if "." not in nama:
            continue
        ns, _, tbl = nama.partition(".")
        out.append((ns, tbl, nama))
    return sorted(out)


def kolom_tabel(ch, db_katalog, nama_iceberg) -> list[str]:
    # system.columns tidak memuat tabel DataLakeCatalog (lazy-load); DESCRIBE bisa.
    rows = ch.query(f"DESCRIBE TABLE {db_katalog}.`{nama_iceberg}`").result_rows
    return [r[0] for r in rows]


def tebak_tipe(ch, src_ref, kolom) -> tuple[str, float]:
    """Kembalikan (tipe, rasio_sukses) untuk satu kolom.

    tipe ∈ {'angka', 'tanggal', 'teks'}.
    """
    col = f"`{kolom}`"
    # Ukur dengan fungsi yang sama dengan yang dipakai view (lihat KOLOM_KOORDINAT).
    konversi = "koordinat_id" if kolom in KOLOM_KOORDINAT else "angka_id"
    # Sampel SAMPEL baris cukup untuk deteksi tipe pada ambang 95% — jauh lebih
    # cepat daripada men-scan Parquet penuh dari object storage per kolom.
    # tgl_struktural = tanggal yang PUNYA struktur tanggal: ada pemisah (-,/),
    # YYYYMM 6-digit, atau nama bulan. Tahun polos 4-digit ("2026") TIDAK masuk
    # sini — ia ambigu (valid angka & tanggal) tapi lebih berguna sebagai angka
    # (mis. kolom `tahun`). Kalau dijadikan Date, "2026"→2026-01-01 merusak
    # logika yearOf di halaman.
    q = f"""
        SELECT
            countIf(bersih_teks({col}) IS NOT NULL) AS non_kosong,
            countIf({konversi}({col}) IS NOT NULL) AS bisa_angka,
            countIf(tanggal_id({col}) IS NOT NULL) AS bisa_tanggal,
            countIf(tanggal_id({col}) IS NOT NULL AND (
                match(bersih_teks({col}), '[-/]')
                OR match(bersih_teks({col}), '^(19|20)[0-9]{{2}}(0[1-9]|1[0-2])$')
                OR match(lower(bersih_teks({col})),
                    'januari|februari|pebruari|maret|april|mei|juni|juli|agustus|september|oktober|november|nopember|desember')
            )) AS tgl_struktural
        FROM (SELECT {col} FROM {src_ref} LIMIT {SAMPEL})
    """
    non_kosong, bisa_angka, bisa_tanggal, tgl_struktural = ch.query(q).result_rows[0]
    if not non_kosong:
        return "teks", 0.0
    r_angka = bisa_angka / non_kosong
    r_tanggal = bisa_tanggal / non_kosong
    r_struktural = tgl_struktural / non_kosong
    # Tanggal menang hanya bila strukturnya tanggal; kalau tidak, angka dulu.
    if r_struktural >= AMBANG_TIPE:
        return "tanggal", r_tanggal
    if r_angka >= AMBANG_TIPE:
        return "angka", r_angka
    if r_tanggal >= AMBANG_TIPE:
        return "tanggal", r_tanggal
    return "teks", max(r_angka, r_tanggal)


EKSPR = {
    "angka": lambda c: f"angka_id(`{c}`)",
    "tanggal": lambda c: f"tanggal_id(`{c}`)",
    "teks": lambda c: f"bersih_teks(`{c}`)",
}


def _ddl(src_ref: str, db: str, tbl: str, kolom: list[str], ekspr_kolom: dict[str, str],
         buang: set[str]) -> str | None:
    """DDL `CREATE OR REPLACE VIEW db.tbl`; None bila semua kolom terbuang."""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", db):
        raise ValueError(f"nama database tidak sah: {db!r}")
    proyeksi = [ekspr_kolom[c] for c in kolom if c not in buang]
    if not proyeksi:
        return None
    isi = ",\n  ".join(proyeksi)
    return f"CREATE OR REPLACE VIEW {db}.{tbl} AS SELECT\n  {isi}\nFROM {src_ref}"


def generate_silver() -> int:
    ch = client()
    db_katalog = os.environ.get("CH_CATALOG_DB", "lake")

    ch.command(f"CREATE DATABASE IF NOT EXISTS {DB_SDI}")
    ch.command(f"CREATE DATABASE IF NOT EXISTS {DB_LAMA}")
    ch.command("CREATE DATABASE IF NOT EXISTS _silver_meta")
    ch.command(
        """
        CREATE TABLE IF NOT EXISTS _silver_meta.kolom_tipe (
            tabel String, kolom String, tipe String, rasio_sukses Float64,
            dipromosikan UInt8, dibuat_pada DateTime DEFAULT now()
        ) ENGINE = MergeTree ORDER BY (tabel, kolom)
        """
    )
    ch.command("TRUNCATE TABLE _silver_meta.kolom_tipe")

    tabel = bronze_tables(ch, db_katalog)
    print(f"{len(tabel)} tabel Bronze → {DB_SDI} + {DB_LAMA} (ambang tipe {AMBANG_TIPE:.0%})\n", flush=True)

    dibuat_sdi = 0
    dibuat_lama = 0
    meta_rows = []
    for ns, tbl, nama_iceberg in tabel:
        # Proses hanya namespace dataset (bronze_sdi/bronze_file/bronze_sec).
        # bronze_meta* = tabel metadata (punya kolom Int64), bukan untuk di-Silver-kan.
        if not ns.startswith("bronze") or ns.startswith("bronze_meta"):
            continue
        src_ref = f"{db_katalog}.`{nama_iceberg}`"
        try:
            kolom = kolom_tabel(ch, db_katalog, nama_iceberg)
        except Exception as e:  # noqa: BLE001
            print(f"  {tbl}: GAGAL baca kolom: {e}", flush=True)
            continue

        # Tipe ditebak sekali per kolom, lalu dipakai kedua database — `id` pun
        # ikut ditebak (dibutuhkan `silver_sdi`) walau tidak masuk audit tipe.
        ekspr_kolom: dict[str, str] = {}
        for c in kolom:
            if c in AUDIT:
                ekspr_kolom[c] = f"`{c}`"
                continue
            tipe, rasio = ("teks", 0.0) if c in KOLOM_TEKS else tebak_tipe(ch, src_ref, c)
            ekspr = f"koordinat_id(`{c}`)" if tipe == "angka" and c in KOLOM_KOORDINAT else EKSPR[tipe](c)
            ekspr_kolom[c] = f"{ekspr} AS `{c}`"
            # Audit `kolom_tipe` sengaja tidak memuat kolom buangan: quality gate
            # memakainya untuk memilih kolom yang diperiksa di `silver.*`.
            if c not in KOLOM_BUANG:
                meta_rows.append([tbl, c, tipe, round(rasio, 4), 1 if tipe != "teks" else 0])

        ddl_sdi = _ddl(src_ref, DB_SDI, tbl, kolom, ekspr_kolom, KOLOM_BUANG_SDI)
        ddl_lama = _ddl(src_ref, DB_LAMA, tbl, kolom, ekspr_kolom, KOLOM_BUANG)

        if ddl_sdi:
            try:
                ch.command(ddl_sdi)
                dibuat_sdi += 1
            except Exception as e:  # noqa: BLE001
                print(f"  {DB_SDI}.{tbl}: GAGAL buat view: {e}", flush=True)

        if ddl_lama and TULIS_LAMA:
            try:
                ch.command(ddl_lama)
                dibuat_lama += 1
            except Exception as e:  # noqa: BLE001
                print(f"  {DB_LAMA}.{tbl}: GAGAL buat view: {e}", flush=True)

    if meta_rows:
        # dibuat_pada diisi oleh DEFAULT now() — jangan kirim None ke kolom DateTime.
        ch.insert(
            "_silver_meta.kolom_tipe",
            meta_rows,
            column_names=["tabel", "kolom", "tipe", "rasio_sukses", "dipromosikan"],
        )

    dipromosikan = sum(1 for r in meta_rows if r[4])
    print(f"\nView {DB_SDI} dibuat: {dibuat_sdi} | {DB_LAMA} transisi: {dibuat_lama}"
          + ("" if TULIS_LAMA else " (dilewati: CH_TULIS_SILVER_LAMA=0)"))
    print(f"Kolom total: {len(meta_rows)}, dipromosikan (angka/tanggal): {dipromosikan}")
    return 0 if dibuat_sdi else 1


def main() -> int:
    return generate_silver()


if __name__ == "__main__":
    sys.exit(main())
