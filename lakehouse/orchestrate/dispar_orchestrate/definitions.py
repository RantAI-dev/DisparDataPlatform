"""Definisi Dagster: pipeline lakehouse sebagai satu jalur linier.

Graf aset inilah bukti visual arsitektur Bronze→Silver→Gold yang diminta MoM —
ketergantungan antar-aset menghasilkan lineage otomatis di UI Dagster.

    bronze_sdi → bronze_files → bronze_sekunder → sdi_meta
        → lake_db → functions_dim
        → silver_sdi → quality_gate
        → silver_core → curated_gold
        → gold_p0 → gold_p1 → gold_katalog
        → gold_iceberg → flush_data_api

Fase 3 Medallion menghapus percabangan buntu lama (`konform` vs `curated_gold`):
keduanya tetap dijalankan selama transisi — pembaca tayang masih memakai
`serving.*`/`konform.*` — tetapi kini berada di jalur yang sama, sehingga setiap
run harian berakhir dengan Gold segar + cache Data API ter-flush.

Nama aset mengikuti lapisan, bukan nama modul: `silver_sdi` adalah
`generate_silver` (view auto-typed), `silver_core` adalah konform, dan
`curated_gold` adalah SQL kurasi Silver + `serving.*` lama.
"""

from __future__ import annotations

import os

from dagster import (
    DagsterRunStatus,
    DefaultScheduleStatus,
    DefaultSensorStatus,
    Definitions,
    RunStatusSensorContext,
    ScheduleDefinition,
    asset,
    define_asset_job,
    run_status_sensor,
)

from dispar_ingest import refresh
from dispar_ingest.notify import notify
from dispar_ingest.run_bronze import ingest_files, ingest_sdi
from dispar_ingest.secondary_ingest import ingest_secondary
from dispar_ingest.silver import generate_silver


# Bronze ditulis berurutan (sdi -> files -> sekunder): ketiganya meng-append ke
# tabel yang sama, bronze_meta.ingest_log, dan commit Iceberg paralel ke satu
# tabel saling menggagalkan.
@asset(group_name="bronze", description="Tarik 183 dataset SDI ke Iceberg (all-string + audit)")
def bronze_sdi(context) -> None:
    laporan = ingest_sdi()
    context.add_output_metadata({"berhasil": laporan["berhasil"], "baris": laporan["baris_total"]})


@asset(
    group_name="bronze",
    deps=[bronze_sdi],
    description="Tarik berkas lokal (TSV/CSV/XLSX/JSON) dari registri ke Iceberg",
)
def bronze_files(context) -> None:
    laporan = ingest_files()
    context.add_output_metadata({"berhasil": laporan["berhasil"], "baris": laporan["baris_total"]})


@asset(
    group_name="bronze",
    deps=[bronze_files],
    description="Tarik dataset sekunder dari registri ke Iceberg (bronze_sec + meta)",
)
def bronze_sekunder(context) -> None:
    laporan = ingest_secondary()
    context.add_output_metadata({
        "dataset": laporan["dataset"],
        "diperbarui": laporan["diperbarui"],
        "dilewati": laporan["dilewati"],
    })


@asset(
    group_name="bronze",
    deps=[bronze_sekunder],
    description="Tangkap metadata katalog & definisi kolom SDI ke bronze_meta, lalu isi total",
)
def sdi_meta(context) -> None:
    from dispar_ingest.meta import capture_metadata, fill_totals
    laporan = capture_metadata()
    terisi = fill_totals()
    context.add_output_metadata({
        "katalog": laporan["katalog"],
        "sync": laporan["sync"],
        "kolom": laporan["kolom"],
        "total_terisi": terisi,
    })


@asset(group_name="silver", deps=[sdi_meta],
       description="Sambungkan ClickHouse ke katalog Iceberg")
def lake_db(context) -> None:
    context.log.info(refresh.recreate_lake_db() or "")


@asset(group_name="silver", deps=[lake_db],
       description="Fungsi konversi Indonesia + dimensi (negara/bulan/wilayah/periode/indikator)")
def functions_dim(context) -> None:
    context.log.info(refresh.apply_functions_dim())


@asset(group_name="silver", deps=[functions_dim],
       description="Inferensi tipe otomatis → 180+ view `silver_sdi.*` (+ salinan transisi `silver.*`)")
def silver_sdi(context) -> None:
    # Sejak Fase 3 rumah view SDI adalah `silver_sdi`; `silver.*` tetap ditulis
    # selama transisi karena pembaca tayang belum pindah (env
    # CH_TULIS_SILVER_LAMA=0 mematikan salinan itu saat menyiapkan pra-deploy).
    generate_silver()


@asset(group_name="silver", deps=[silver_sdi],
       description="Gate kualitas: karantina baris gagal-konversi + deteksi anomali (row drop/null)")
def quality_gate(context) -> None:
    from dispar_ingest.quality import run_quality
    r = run_quality(fail_on_error=True)
    context.add_output_metadata({
        "pass": r["pass"], "warn": r["warn"], "fail": r["fail"],
        "karantina_baris": r["karantina_baris"],
    })
    if r["fails"]:
        # Alert tapi jangan blokir Gold total — data lama tetap tersaji.
        notify("Quality gate menemukan masalah: " + "; ".join(r["fails"][:5]), "warn")


@asset(
    group_name="silver",
    deps=[quality_gate],
    description="Silver Core: penerapan SQL konform terstruktur + uji kontrak dimensi/fakta",
)
def silver_core(context) -> None:
    from dispar_ingest.konform import terapkan, uji

    laporan_terapkan = terapkan(mode="lake")
    # Berkas yang gagal tidak menghentikan job, tapi harus terlihat di log run.
    for e in laporan_terapkan.get("error_detail", []):
        context.log.warning(f"konform: {e['berkas']} gagal diterapkan: {e['error'][:500]}")
    if laporan_terapkan.get("berkas_error"):
        notify(f"Konform: {laporan_terapkan['berkas_error']} berkas SQL gagal diterapkan", "warn")
    laporan_uji = uji(mode="lake")
    context.add_output_metadata({
        "jumlah_objek": laporan_terapkan.get("jumlah_objek", 0),
        "berkas_error": laporan_terapkan.get("berkas_error", 0),
        "uji_lulus": laporan_uji.get("lulus", 0),
        "uji_gagal": laporan_uji.get("gagal", 0),
    })


@asset(group_name="gold", deps=[silver_core],
       description="Kurasi Silver + mart `serving.*` lama (transisi pembaca tayang)")
def curated_gold(context) -> None:
    context.log.info(refresh.apply_curated_gold())


@asset(group_name="gold", deps=[curated_gold],
       description="Mart Gold P0 (wisman, wisnus, DTW, PDRB Ekraf, target RPJMD) — swap atomik via _staging")
def gold_p0(context) -> None:
    # Fase 1 Medallion: mart dibangun di database `_staging` lalu ditukar atomik
    # ke `gold` (lihat transform/mart.py). `serving.*` lama tetap dibangun oleh
    # `curated_gold` sampai konsumen Fase 2 pindah.
    from lakehouse.transform.marts_p0 import bangun_semua, klien

    hasil = bangun_semua(klien())
    context.add_output_metadata({"mart": list(hasil), "mode": list(hasil.values())})
    context.log.info(f"gold_p0: {hasil}")


@asset(group_name="gold", deps=[gold_p0],
       description="Mart Gold P1 (tenaga kerja, akomodasi, GMTI, indeks GCI/GPCI, kuliner, event, atlas) — swap atomik")
def gold_p1(context) -> None:
    # Fase 2 Medallion: mart P1 dibangun di `_staging` lalu ditukar atomik ke
    # `gold` (lihat transform/mart.py). Konsumen (dispar-data-api & platform-v2)
    # pindah bertahap; `serving.*` lama tetap dibangun `curated_gold`.
    from lakehouse.transform.marts_p1 import bangun_semua, klien

    hasil = bangun_semua(klien())
    context.add_output_metadata({"mart": list(hasil), "mode": list(hasil.values())})
    context.log.info(f"gold_p1: {hasil}")


@asset(group_name="gold", deps=[gold_p1],
       description="Katalog medallion: Bronze/Silver/Silver Core/Gold + domain, kualitas, karantina, lineage")
def gold_katalog(context) -> None:
    # `gold.mart_katalog_medallion` dibangun dari katalog ClickHouse + definisi
    # mart (lihat transform/katalog.py). Butuh akun `dispar` (`system.*`), jadi
    # hanya pipeline yang membangunnya — app cukup SELECT hasilnya.
    from lakehouse.transform.katalog import bangun as bangun_katalog, klien

    mode = bangun_katalog(klien())
    context.add_output_metadata({"mode": mode, "tabel": "gold.mart_katalog_medallion"})


@asset(group_name="gold", deps=[gold_katalog],
       description="Publikasi mart Gold ke Iceberg (portabilitas Oracle/Trino/Spark)")
def gold_iceberg(context) -> None:
    from dispar_ingest.publish import publish_marts
    context.log.info(str(publish_marts()))


@asset(group_name="serving", deps=[gold_iceberg],
       description="Kosongkan cache Data API setelah data baru masuk (tidak pernah menggagalkan job)")
def flush_data_api(context) -> None:
    from dispar_ingest.flush_data_api import flush_cache
    hasil = flush_cache()
    (context.log.warning if hasil.startswith("gagal") else context.log.info)(f"flush Data API {hasil}")


# ── Aset operasional base lakehouse (backup, maintenance) ──────────────────
@asset(group_name="ops", description="Backup inkremental bucket Iceberg ke storage backup (S3→S3)")
def backup_lake(context) -> None:
    from dispar_ingest.backup import run_backup
    # Target backup stabil (default "latest", atau configurable via LAKE_BACKUP_TARGET).
    # Dengan target stabil, find(prefix) mendeteksi objek yang sudah tersalin
    # sehingga run harian bersifat benar-benar inkremental (hanya objek baru/berubah).
    target = os.environ.get("LAKE_BACKUP_TARGET", "latest")
    r = run_backup(target)
    context.add_output_metadata({
        "objek_disalin": r["objek_disalin"],
        "objek_dilewati_sama": r["objek_dilewati_sama"],
        "bytes_disalin": r["bytes_disalin"],
        "offsite": r["offsite"],
    })
    if not r["offsite"]:
        notify("Backup jalan tapi BELUM offsite (set BACKUP_S3_ENDPOINT untuk proteksi disk mati).", "warn")


@asset(group_name="ops", description="Expire snapshot Iceberg lama (anti-bloat metadata/storage)")
def iceberg_maintenance(context) -> None:
    from dispar_ingest.maintenance import run_maintenance
    r = run_maintenance()
    context.add_output_metadata({"snapshot_diexpire": r["snapshot_diexpire"], "tabel": r["tabel"]})


refresh_job = define_asset_job(
    "refresh_lakehouse",
    selection=[
        bronze_sdi,
        bronze_files,
        bronze_sekunder,
        sdi_meta,
        lake_db,
        functions_dim,
        silver_sdi,
        quality_gate,
        silver_core,
        curated_gold,
        gold_p0,
        gold_p1,
        gold_katalog,
        gold_iceberg,
        flush_data_api,
    ],
)
ops_job = define_asset_job("ops_backup_maintenance", selection=[backup_lake, iceberg_maintenance])

# Refresh harian 02:00 — penarikan SDI + rebuild lakehouse (satu-satunya yang
# menyentuh API SDI, di belakang). default_status RUNNING = aktif otomatis.
daily = ScheduleDefinition(
    job=refresh_job,
    cron_schedule="0 2 * * *",
    default_status=DefaultScheduleStatus.RUNNING,
)
# Backup + maintenance harian 04:00 (setelah refresh selesai).
ops_daily = ScheduleDefinition(
    job=ops_job,
    cron_schedule="0 4 * * *",
    default_status=DefaultScheduleStatus.RUNNING,
)


# ── Alerting: kirim webhook saat run gagal ──────────────────────────────────
@run_status_sensor(
    run_status=DagsterRunStatus.FAILURE,
    default_status=DefaultSensorStatus.RUNNING,
)
def alert_on_failure(context: RunStatusSensorContext) -> None:
    job = context.dagster_run.job_name
    notify(f"Pipeline GAGAL: job '{job}' (run {context.dagster_run.run_id[:8]}). Cek Dagster UI.", "error")


defs = Definitions(
    assets=[
        bronze_sdi,
        bronze_files,
        bronze_sekunder,
        sdi_meta,
        lake_db,
        functions_dim,
        silver_sdi,
        quality_gate,
        silver_core,
        curated_gold,
        gold_p0,
        gold_p1,
        gold_katalog,
        gold_iceberg,
        flush_data_api,
        backup_lake,
        iceberg_maintenance,
    ],
    jobs=[refresh_job, ops_job],
    schedules=[daily, ops_daily],
    sensors=[alert_on_failure],
)
