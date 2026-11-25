"""Uji definisi Dagster Fase 3 Medallion (`lakehouse/orchestrate/.../definitions.py`).

Tidak butuh ClickHouse: yang diuji adalah bentuk graf aset —
  1. seluruh pipeline `refresh_lakehouse` adalah SATU jalur linier
     (bronze → lake_db → silver_sdi → quality_gate → silver_core →
     curated_gold → gold_p0 → gold_p1 → gold_katalog → gold_iceberg →
     flush_data_api), tanpa cabang buntu;
  2. aset lama (`silver_auto`, `konform`) sudah berganti nama;
  3. job, jadwal, dan sensor tetap terdaftar.
"""

from __future__ import annotations

from dagster import AssetKey

from dispar_orchestrate import definitions as d

# Urutan yang WAJIB dipegang: setiap aset hanya bergantung pada aset sebelumnya.
JALUR = (
    "bronze_sdi",
    "bronze_files",
    "bronze_sekunder",
    "sdi_meta",
    "lake_db",
    "functions_dim",
    "silver_sdi",
    "quality_gate",
    "silver_core",
    "curated_gold",
    "gold_p0",
    "gold_p1",
    "gold_katalog",
    "gold_iceberg",
    "flush_data_api",
)


def _graf():
    return d.defs.resolve_asset_graph()


def _kunci(nama: str) -> AssetKey:
    return AssetKey(nama)


def test_seluruh_aset_pipeline_ada():
    nama = {k.to_user_string() for k in _graf().get_all_asset_keys()}
    assert set(JALUR) <= nama


def test_aset_lama_sudah_berganti_nama():
    nama = {k.to_user_string() for k in _graf().get_all_asset_keys()}
    assert "silver_auto" not in nama
    assert "konform" not in nama


def test_jalur_linier_tanpa_cabang():
    g = _graf()
    # `lake_db` menyatukan empat aset Bronze (satu-satunya pertemuan di graf);
    # setelah itu setiap aset hanya bergantung pada aset sebelumnya.
    for sebelumnya, sesudahnya in zip(JALUR, JALUR[1:]):
        induk = {k.to_user_string() for k in g.get(_kunci(sesudahnya)).parent_keys}
        if sesudahnya == "lake_db":
            assert induk == {"sdi_meta"}, induk
        else:
            assert induk == {sebelumnya}, f"{sesudahnya} harus bergantung hanya pada {sebelumnya}, dapat {induk}"


def test_hanya_aset_terakhir_tanpa_hilir():
    g = _graf()
    for nama in JALUR[:-1]:
        anak = {k.to_user_string() for k in g.get(_kunci(nama)).child_keys}
        assert anak, f"{nama} tidak punya hilir — cabang buntu"
    assert not g.get(_kunci(JALUR[-1])).child_keys


def test_urutan_refresh_lakehouse():
    seleksi = str(d.refresh_job.selection)
    for nama in JALUR:
        assert f'key:"{nama}"' in seleksi, f"{nama} tidak ikut job refresh_lakehouse"
    assert seleksi.count('key:"') == len(JALUR), seleksi


def test_jadwal_dan_sensor_terdaftar():
    assert {j.name for j in d.defs.jobs} >= {"refresh_lakehouse", "ops_backup_maintenance"}
    assert d.daily.cron_schedule == "0 2 * * *"
    assert d.ops_daily.cron_schedule == "0 4 * * *"
    assert d.alert_on_failure.name == "alert_on_failure"
