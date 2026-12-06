"""Klien WebAPI resmi BPS (webapi.bps.go.id) & ingest Bronze otomatis.

Menggantikan alur unduh CSV manual untuk tiga deret waktu bulanan resmi BPS:
  1. Wisnus per kota/kabupaten tujuan DKI Jakarta (domain 3100, var 1330)
     → bronze_sec.wisnus_perjalanan_per_kota_tujuan
  2. Wisman per pintu masuk bulanan (domain 3100 var 238 untuk 3 pintu DKI,
     dilengkapi domain 0000 var 1150 Soekarno-Hatta untuk tahun yang belum
     rilis di BPS DKI)
     → bronze_sec.wisman_per_pintu_masuk_bulanan_bps
  3. Tingkat Penghunian Kamar (TPK) Hotel Bintang DKI Jakarta (domain 3100, var 1186)
     → bronze_file.hotel_tpk

Prinsip keamanan & keandalan:
  - API key dibaca dari env `BPS_API_KEY` (tidak pernah ditulis ke repo, log,
    pesan error, ataupun kolom `_source_url`).
  - Fungsi parsing murni dipisah dari jaringan agar 100% bisa diuji tanpa internet.
  - Bila `BPS_API_KEY` belum diset, `ingest_bps()` melewati proses dengan aman
    tanpa menghapus data Bronze yang sudah ada.
  - Dedup berbasis sha256 terhadap `bronze_meta.ingest_log`: data yang tidak
    berubah tidak menulis ulang snapshot Iceberg.

Pemakaian CLI:
    python -m dispar_ingest.bps                 # ingest ke Iceberg (in-network)
    python -m dispar_ingest.bps --sync-repo     # perbarui JSON fallback di repo
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

API_BASE = "https://webapi.bps.go.id/v1/api/list"

DOMAIN_DKI = "3100"
DOMAIN_NASIONAL = "0000"

VAR_WISNUS_KOTA = 1330
VAR_WISNUS_PROVINSI_NASIONAL = 2201
VAR_WISMAN_PINTU_DKI = 238
VAR_WISMAN_PINTU_NASIONAL = 1150
VAR_HOTEL_TPK_BINTANG = 1186

# Rentang tahun minimal yang ditarik dari BPS WebAPI agar tetap konsisten & cepat.
MIN_YEAR_WISNUS = 2019
MIN_YEAR_WISMAN = 2019
MIN_YEAR_TPK = 2021

_BULAN_MAP = {
    "januari": 1,
    "februari": 2,
    "pebruari": 2,
    "maret": 3,
    "april": 4,
    "mei": 5,
    "juni": 6,
    "juli": 7,
    "agustus": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "nopember": 11,
    "desember": 12,
}


class BpsError(RuntimeError):
    """Kesalahan saat memanggil atau mengurai respons WebAPI BPS."""


# ── Utilitas murni ───────────────────────────────────────────────────────────


def _bulan_ke_nomor(label: str) -> int | None:
    bersih = re.sub(r"\s+", " ", (label or "").strip().lower())
    return _BULAN_MAP.get(bersih)


def _as_number(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if s in ("", "-", "…", "...", "null", "None"):
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def _as_int_or_none(val: Any) -> int | None:
    num = _as_number(val)
    if num is None:
        return None
    return int(round(num))


def _hash_rows(rows: list[dict[str, Any]]) -> str:
    row_strings = sorted(json.dumps(r, sort_keys=True, ensure_ascii=False) for r in rows)
    h = hashlib.sha256()
    for rs in row_strings:
        h.update(rs.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def _dc_key(vervar_val: Any, var_val: Any, turvar_val: Any, th_val: Any, turtahun_val: Any) -> str:
    return f"{vervar_val}{var_val}{turvar_val}{th_val}{turtahun_val}"


def _ambil_var_id(payload: dict[str, Any], default: int) -> int:
    var_list = payload.get("var") or []
    if var_list and isinstance(var_list[0], dict) and "val" in var_list[0]:
        return int(var_list[0]["val"])
    return default


def _ambil_tahun_list(payload: dict[str, Any]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for item in payload.get("tahun") or []:
        if not isinstance(item, dict):
            continue
        lbl = str(item.get("label", "")).strip()
        if lbl.isdigit():
            out.append((int(item["val"]), int(lbl)))
    return out


# ── Parser murni (tanpa jaringan) ────────────────────────────────────────────


def parse_years(payload: dict[str, Any], min_year: int | None = None) -> list[tuple[int, int]]:
    """Urai respons `/model/th` → daftar `(th_id, tahun)` urut naik."""
    if payload.get("status") != "OK":
        raise BpsError(f"Respons tahun BPS tidak OK: {payload.get('message') or payload.get('status')}")
    data = payload.get("data")
    if not isinstance(data, list) or len(data) < 2 or not isinstance(data[1], list):
        return []
    out: list[tuple[int, int]] = []
    for item in data[1]:
        if not isinstance(item, dict):
            continue
        lbl = str(item.get("th", "")).strip()
        if not lbl.isdigit():
            continue
        yr = int(lbl)
        if min_year is not None and yr < min_year:
            continue
        out.append((int(item["th_id"]), yr))
    return sorted(out, key=lambda x: x[1])


def parse_wisnus_kota_tujuan(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Urai respons BPS DKI var 1330 (Perjalanan Wisnus per Kab/Kota Tujuan).

    Memeriksa konsistensi matematis: jumlah 6 kab/kota per bulan == baris 'DKI Jakarta'.
    Baris agregat 'DKI Jakarta' dan kolom 'Tahunan' tidak disimpan.
    """
    if payload.get("status") != "OK" or payload.get("data-availability") != "available":
        return []

    var_id = _ambil_var_id(payload, VAR_WISNUS_KOTA)
    dc: dict[str, Any] = payload.get("datacontent") or {}
    turvar_list = payload.get("turvar") or [{"val": 0, "label": "Tidak ada"}]
    turvar_val = turvar_list[0]["val"] if turvar_list else 0
    tahun_list = _ambil_tahun_list(payload)

    bulan_items: list[tuple[Any, int]] = []
    for tt in payload.get("turtahun") or []:
        no = _bulan_ke_nomor(str(tt.get("label", "")))
        if no is not None:
            bulan_items.append((tt["val"], no))

    kota_items: list[tuple[Any, str]] = []
    dki_val: Any = None
    for vv in payload.get("vervar") or []:
        lbl = re.sub(r"\s+", " ", str(vv.get("label", "")).strip())
        if not lbl:
            continue
        if lbl.lower() == "dki jakarta":
            dki_val = vv["val"]
        else:
            kota_items.append((vv["val"], lbl))

    rows: list[dict[str, Any]] = []
    for th_val, tahun in tahun_list:
        for tt_val, bulan in bulan_items:
            sum_kota = 0
            month_rows: list[dict[str, Any]] = []
            for vv_val, kota in kota_items:
                k = _dc_key(vv_val, var_id, turvar_val, th_val, tt_val)
                val = _as_int_or_none(dc.get(k))
                if val is None:
                    continue
                sum_kota += val
                month_rows.append(
                    {
                        "tahun": str(tahun),
                        "bulan": str(bulan),
                        "periode": f"{tahun}-{bulan:02d}",
                        "kota_tujuan": kota,
                        "jumlah_perjalanan": val,
                    }
                )
            if not month_rows:
                continue
            if dki_val is not None:
                k_dki = _dc_key(dki_val, var_id, turvar_val, th_val, tt_val)
                dki_total = _as_int_or_none(dc.get(k_dki))
                if dki_total is not None and dki_total != sum_kota:
                    raise BpsError(
                        f"Konsistensi wisnus {tahun}-{bulan:02d} gagal: "
                        f"jumlah kota={sum_kota} != DKI Jakarta={dki_total}"
                    )
            rows.extend(month_rows)

    return sorted(rows, key=lambda r: (r["periode"], r["kota_tujuan"]))


def parse_wisnus_dki_nasional(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Urai respons BPS Pusat var 2201 — khusus baris provinsi DKI JAKARTA.

    Dipakai untuk melengkapi bulan terbaru yang sudah rilis di BPS Pusat tetapi
    belum dipecah per 6 kab/kota di BPS DKI var 1330. Nilai `kota_tujuan`
    diset 'DKI Jakarta' agar lolos kontrak `konform.dim_wilayah_kunci` (kode 31).
    """
    if payload.get("status") != "OK" or payload.get("data-availability") != "available":
        return []

    var_id = _ambil_var_id(payload, VAR_WISNUS_PROVINSI_NASIONAL)
    dc: dict[str, Any] = payload.get("datacontent") or {}
    turvar_list = payload.get("turvar") or [{"val": 0}]
    turvar_val = turvar_list[0]["val"]
    tahun_list = _ambil_tahun_list(payload)

    dki_val: Any = None
    for vv in payload.get("vervar") or []:
        lbl = re.sub(r"\s+", " ", str(vv.get("label", "")).strip()).lower()
        if lbl == "dki jakarta":
            dki_val = vv["val"]
            break
    if dki_val is None:
        return []

    bulan_items: list[tuple[Any, int]] = []
    for tt in payload.get("turtahun") or []:
        no = _bulan_ke_nomor(str(tt.get("label", "")))
        if no is not None:
            bulan_items.append((tt["val"], no))

    rows: list[dict[str, Any]] = []
    for th_val, tahun in tahun_list:
        for tt_val, bulan in bulan_items:
            k = _dc_key(dki_val, var_id, turvar_val, th_val, tt_val)
            val = _as_int_or_none(dc.get(k))
            if val is None:
                continue
            rows.append(
                {
                    "tahun": str(tahun),
                    "bulan": str(bulan),
                    "periode": f"{tahun}-{bulan:02d}",
                    "kota_tujuan": "DKI Jakarta",
                    "jumlah_perjalanan": val,
                }
            )
    return sorted(rows, key=lambda r: (r["periode"], r["kota_tujuan"]))


def merge_wisnus_kota(
    dki_rows: list[dict[str, Any]],
    nasional_dki_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Gabungkan rincian 6 kota BPS DKI (prioritas) dengan total DKI BPS Pusat
    untuk periode terbaru yang belum tersedia di BPS DKI."""
    covered_periods = {r["periode"] for r in dki_rows}
    merged = list(dki_rows)
    for r in nasional_dki_rows:
        if r["periode"] not in covered_periods:
            merged.append(r)
    return sorted(merged, key=lambda r: (r["periode"], r["kota_tujuan"]))


def parse_wisman_pintu_dki(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Urai respons BPS DKI var 238 (Wisman DKI per Pintu Masuk & Bulan).

    Vervar = bulan, turvar = pintu masuk (Soekarno-Hatta, Halim, Tanjung Priok, Jumlah).
    """
    if payload.get("status") != "OK" or payload.get("data-availability") != "available":
        return []

    var_id = _ambil_var_id(payload, VAR_WISMAN_PINTU_DKI)
    dc: dict[str, Any] = payload.get("datacontent") or {}
    tahun_list = _ambil_tahun_list(payload)
    turtahun_list = payload.get("turtahun") or [{"val": 0}]
    turtahun_val = turtahun_list[0]["val"]

    bulan_items: list[tuple[Any, int]] = []
    for vv in payload.get("vervar") or []:
        no = _bulan_ke_nomor(str(vv.get("label", "")))
        if no is not None:
            bulan_items.append((vv["val"], no))

    pintu_items: list[tuple[Any, str]] = []
    jumlah_val: Any = None
    for tv in payload.get("turvar") or []:
        lbl = re.sub(r"\s+", " ", str(tv.get("label", "")).strip())
        if not lbl:
            continue
        if lbl.lower() == "jumlah":
            jumlah_val = tv["val"]
        else:
            pintu_items.append((tv["val"], lbl))

    rows: list[dict[str, Any]] = []
    for th_val, tahun in tahun_list:
        for vv_val, bulan in bulan_items:
            sum_pintu = 0
            month_rows: list[dict[str, Any]] = []
            for tv_val, pintu in pintu_items:
                k = _dc_key(vv_val, var_id, tv_val, th_val, turtahun_val)
                val = _as_int_or_none(dc.get(k))
                if val is None:
                    continue
                sum_pintu += val
                month_rows.append(
                    {
                        "tahun": str(tahun),
                        "bulan": str(bulan),
                        "periode": f"{tahun}-{bulan:02d}",
                        "pintu_masuk": pintu,
                        "jumlah_kunjungan": val,
                    }
                )
            if not month_rows:
                continue
            if jumlah_val is not None:
                k_jml = _dc_key(vv_val, var_id, jumlah_val, th_val, turtahun_val)
                jml_total = _as_int_or_none(dc.get(k_jml))
                if jml_total is not None and jml_total != sum_pintu:
                    # Sebagian arsip lama BPS DKI (mis. 2019-10) punya selisih di kolom
                    # agregat 'Jumlah' mereka sendiri; catat peringatan tanpa menggagalkan
                    # seluruh penarikan karena yang disimpan adalah rincian per pintu.
                    print(
                        f"  PERINGATAN konsistensi wisman DKI {tahun}-{bulan:02d}: "
                        f"jumlah pintu={sum_pintu} != Jumlah={jml_total}",
                        flush=True,
                    )
            rows.extend(month_rows)

    return sorted(rows, key=lambda r: (r["periode"], r["pintu_masuk"]))


def parse_wisman_soetta_nasional(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Urai respons BPS Pusat var 1150 — khusus baris Soekarno-Hatta.

    Nama pintu diseragamkan ke 'Bandara Soekarno-Hatta' agar cocok dengan
    var 238 dan kamus `data/referensi/pintu-masuk.csv`.
    """
    if payload.get("status") != "OK" or payload.get("data-availability") != "available":
        return []

    var_id = _ambil_var_id(payload, VAR_WISMAN_PINTU_NASIONAL)
    dc: dict[str, Any] = payload.get("datacontent") or {}
    turvar_list = payload.get("turvar") or [{"val": 0}]
    turvar_val = turvar_list[0]["val"]
    tahun_list = _ambil_tahun_list(payload)

    soetta_val: Any = None
    for vv in payload.get("vervar") or []:
        lbl = re.sub(r"\s+", " ", str(vv.get("label", "")).strip()).lower()
        if "soekarno" in lbl and "hatta" in lbl:
            soetta_val = vv["val"]
            break
    if soetta_val is None:
        return []

    bulan_items: list[tuple[Any, int]] = []
    for tt in payload.get("turtahun") or []:
        no = _bulan_ke_nomor(str(tt.get("label", "")))
        if no is not None:
            bulan_items.append((tt["val"], no))

    rows: list[dict[str, Any]] = []
    for th_val, tahun in tahun_list:
        for tt_val, bulan in bulan_items:
            k = _dc_key(soetta_val, var_id, turvar_val, th_val, tt_val)
            val = _as_int_or_none(dc.get(k))
            if val is None:
                continue
            rows.append(
                {
                    "tahun": str(tahun),
                    "bulan": str(bulan),
                    "periode": f"{tahun}-{bulan:02d}",
                    "pintu_masuk": "Bandara Soekarno-Hatta",
                    "jumlah_kunjungan": val,
                }
            )

    return sorted(rows, key=lambda r: (r["periode"], r["pintu_masuk"]))


def merge_wisman_pintu(
    dki_rows: list[dict[str, Any]],
    nasional_soetta_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Gabungkan 3 pintu BPS DKI (prioritas) dengan Soekarno-Hatta BPS Pusat
    untuk periode yang belum tersedia di BPS DKI."""
    covered_periods = {r["periode"] for r in dki_rows}
    merged = list(dki_rows)
    for r in nasional_soetta_rows:
        if r["periode"] not in covered_periods:
            merged.append(r)
    return sorted(merged, key=lambda r: (r["periode"], r["pintu_masuk"]))


def parse_hotel_tpk(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Urai respons BPS DKI var 1186 (TPK menurut Klasifikasi Hotel Bintang).

    Menghasilkan skema yang identik dengan `data/statis/hotel-tpk.json`:
      {bintang: 'BINTANG 1'..'BINTANG 5', nilai: float, periode: 'YYYYMM'}
    Baris 'Rata-rata' tidak dimasukkan agar konsisten dengan struktur lama.
    """
    if payload.get("status") != "OK" or payload.get("data-availability") != "available":
        return []

    var_id = _ambil_var_id(payload, VAR_HOTEL_TPK_BINTANG)
    dc: dict[str, Any] = payload.get("datacontent") or {}
    tahun_list = _ambil_tahun_list(payload)
    turtahun_list = payload.get("turtahun") or [{"val": 0}]
    turtahun_val = turtahun_list[0]["val"]

    bulan_items: list[tuple[Any, int]] = []
    for vv in payload.get("vervar") or []:
        no = _bulan_ke_nomor(str(vv.get("label", "")))
        if no is not None:
            bulan_items.append((vv["val"], no))

    bintang_items: list[tuple[Any, str]] = []
    for tv in payload.get("turvar") or []:
        lbl = re.sub(r"\s+", " ", str(tv.get("label", "")).strip()).upper()
        if re.match(r"^BINTANG\s+[1-5]$", lbl):
            bintang_items.append((tv["val"], lbl))

    rows: list[dict[str, Any]] = []
    for th_val, tahun in tahun_list:
        for vv_val, bulan in bulan_items:
            periode = f"{tahun}{bulan:02d}"
            for tv_val, bintang in bintang_items:
                k = _dc_key(vv_val, var_id, tv_val, th_val, turtahun_val)
                val = _as_number(dc.get(k))
                if val is None:
                    continue
                rows.append(
                    {
                        "bintang": bintang,
                        "nilai": round(val, 2),
                        "periode": periode,
                    }
                )

    return sorted(rows, key=lambda r: (r["periode"], r["bintang"]))


# ── Klien jaringan WebAPI BPS ────────────────────────────────────────────────


class BpsClient:
    """Klien HTTP WebAPI BPS dengan retry, rate-limit pacing, & tanpa bocor API key."""

    def __init__(
        self,
        api_key: str | None = None,
        timeout: int = 30,
        max_retries: int = 5,
        min_interval: float = 1.1,
    ) -> None:
        self._api_key = (api_key if api_key is not None else os.environ.get("BPS_API_KEY", "")).strip()
        self.timeout = timeout
        self.max_retries = max_retries
        self.min_interval = min_interval
        self._last_req_ts: float = 0.0
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "DisparDataPlatform/1.0"})

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    def _pace(self) -> None:
        if self.min_interval <= 0:
            return
        now = time.monotonic()
        wait = self.min_interval - (now - self._last_req_ts)
        if wait > 0:
            time.sleep(wait)
        self._last_req_ts = time.monotonic()

    def _get_json(self, path_without_key: str) -> dict[str, Any]:
        if not self._api_key:
            raise BpsError("BPS_API_KEY belum diset")
        url = f"{API_BASE}/{path_without_key}/key/{quote(self._api_key, safe='')}"
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                self._pace()
                resp = self.session.get(url, timeout=self.timeout)
                if resp.status_code == 429 and attempt < self.max_retries:
                    retry_after = resp.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else 5.0 * attempt
                    time.sleep(min(delay, 30.0))
                    continue
                resp.raise_for_status()
                return resp.json()
            except Exception as exc:  # noqa: BLE001
                # Hapus key bila kebetulan muncul di pesan exception requests.
                msg = str(exc).replace(self._api_key, "***")
                last_err = BpsError(f"Gagal memanggil BPS ({path_without_key}): {msg}")
                if attempt < self.max_retries:
                    time.sleep(min(2.0**attempt, 15.0))
        assert last_err is not None
        raise last_err

    def list_years(self, domain: str, var_id: int, min_year: int | None = None) -> list[tuple[int, int]]:
        payload = self._get_json(f"model/th/lang/ind/domain/{domain}/var/{var_id}")
        return parse_years(payload, min_year=min_year)

    def get_data(self, domain: str, var_id: int, th_id: int) -> dict[str, Any]:
        return self._get_json(f"model/data/lang/ind/domain/{domain}/var/{var_id}/th/{th_id}")

    def fetch_wisnus_kota_tujuan(self, min_year: int = MIN_YEAR_WISNUS) -> list[dict[str, Any]]:
        dki_rows: list[dict[str, Any]] = []
        for th_id, _yr in self.list_years(DOMAIN_DKI, VAR_WISNUS_KOTA, min_year=min_year):
            dki_rows.extend(parse_wisnus_kota_tujuan(self.get_data(DOMAIN_DKI, VAR_WISNUS_KOTA, th_id)))

        # Tarik BPS Pusat var 2201 hanya dari tahun terakhir yang ada di BPS DKI ke atas
        # (cukup 1–2 panggilan) untuk mengisi bulan terbaru yang belum dipecah per kota.
        min_nas_year = max((int(r["tahun"]) for r in dki_rows), default=min_year)
        nasional_rows: list[dict[str, Any]] = []
        for th_id, _yr in self.list_years(DOMAIN_NASIONAL, VAR_WISNUS_PROVINSI_NASIONAL, min_year=min_nas_year):
            nasional_rows.extend(
                parse_wisnus_dki_nasional(self.get_data(DOMAIN_NASIONAL, VAR_WISNUS_PROVINSI_NASIONAL, th_id))
            )
        return merge_wisnus_kota(dki_rows, nasional_rows)

    def fetch_wisman_pintu_masuk(self, min_year: int = MIN_YEAR_WISMAN) -> list[dict[str, Any]]:
        dki_rows: list[dict[str, Any]] = []
        for th_id, _yr in self.list_years(DOMAIN_DKI, VAR_WISMAN_PINTU_DKI, min_year=min_year):
            dki_rows.extend(parse_wisman_pintu_dki(self.get_data(DOMAIN_DKI, VAR_WISMAN_PINTU_DKI, th_id)))

        covered_years = {int(r["tahun"]) for r in dki_rows}
        nasional_rows: list[dict[str, Any]] = []
        for th_id, yr in self.list_years(DOMAIN_NASIONAL, VAR_WISMAN_PINTU_NASIONAL, min_year=min_year):
            if yr in covered_years:
                continue
            nasional_rows.extend(
                parse_wisman_soetta_nasional(self.get_data(DOMAIN_NASIONAL, VAR_WISMAN_PINTU_NASIONAL, th_id))
            )
        return merge_wisman_pintu(dki_rows, nasional_rows)

    def fetch_hotel_tpk(self, min_year: int = MIN_YEAR_TPK) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for th_id, _yr in self.list_years(DOMAIN_DKI, VAR_HOTEL_TPK_BINTANG, min_year=min_year):
            rows.extend(parse_hotel_tpk(self.get_data(DOMAIN_DKI, VAR_HOTEL_TPK_BINTANG, th_id)))
        return sorted(rows, key=lambda r: (r["periode"], r["bintang"]))


# ── Ingest Bronze ke Iceberg ─────────────────────────────────────────────────


def _batch_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def ingest_bps(
    client: BpsClient | None = None,
    catalog: Any = None,
    tenant: str | None = None,
) -> dict[str, Any]:
    """Tarik 3 dataset BPS otomatis ke tabel Bronze kanonik di Iceberg.

    Bila `BPS_API_KEY` belum diset (dan `client` tidak disuntikkan), melewati
    dengan aman agar pipeline harian tidak gagal di lingkungan tanpa key.
    """
    from .lake import build_table, get_catalog, write_bronze
    from .meta import append_ingest_log, get_last_success_hashes

    if client is None:
        client = BpsClient()
    if not client.configured:
        print("BPS_API_KEY belum diset — bronze_bps dilewati (data lama tetap terjaga).", flush=True)
        return {
            "status": "dilewati",
            "alasan": "BPS_API_KEY belum diset",
            "diperbarui": 0,
            "dilewati": 0,
            "gagal": [],
            "baris_total": 0,
        }

    if catalog is None:
        catalog = get_catalog()
    tenant = tenant or os.environ.get("TENANT", "dispar-dki")
    batch = _batch_id()
    latest_hashes = get_last_success_hashes(catalog)

    specs = [
        (
            "bps-wisnus-kota-tujuan",
            "bronze_sec",
            "wisnus_perjalanan_per_kota_tujuan",
            "https://webapi.bps.go.id/v1/api/list/model/data/lang/ind/domain/3100/var/1330",
            client.fetch_wisnus_kota_tujuan,
        ),
        (
            "bps-wisman-pintu-masuk",
            "bronze_sec",
            "wisman_per_pintu_masuk_bulanan_bps",
            "https://webapi.bps.go.id/v1/api/list/model/data/lang/ind/domain/3100/var/238",
            client.fetch_wisman_pintu_masuk,
        ),
        (
            "bps-hotel-tpk",
            "bronze_file",
            "hotel_tpk",
            "https://webapi.bps.go.id/v1/api/list/model/data/lang/ind/domain/3100/var/1186",
            client.fetch_hotel_tpk,
        ),
    ]

    diperbarui = 0
    dilewati = 0
    baris_total = 0
    gagal: list[dict[str, str]] = []

    for sumber_id, ns, tabel, source_url, fetcher in specs:
        try:
            rows = fetcher()
            if not rows:
                print(f"  {sumber_id}: KOSONG (tidak menimpa tabel lama)", flush=True)
                append_ingest_log(
                    catalog,
                    sumber_id=sumber_id,
                    namespace=ns,
                    tabel=tabel,
                    sha256="",
                    baris=0,
                    status="kosong",
                )
                continue

            sha = _hash_rows(rows)
            if sha == latest_hashes.get(sumber_id):
                print(f"  {sumber_id}: LEWAT (tidak berubah, {len(rows)} baris)", flush=True)
                dilewati += 1
                baris_total += len(rows)
                continue

            data = build_table(rows, source_url=source_url, batch_id=batch, tenant=tenant)
            if data is None:
                continue
            n = write_bronze(catalog, ns, tabel, data)
            diperbarui += 1
            baris_total += n
            print(f"  {sumber_id} → {ns}.{tabel}: {n} baris (diperbarui)", flush=True)
            append_ingest_log(
                catalog,
                sumber_id=sumber_id,
                namespace=ns,
                tabel=tabel,
                sha256=sha,
                baris=n,
                status="masuk",
            )
        except Exception as exc:  # noqa: BLE001
            print(f"  {sumber_id}: GAGAL: {exc}", flush=True)
            traceback.print_exc(limit=1)
            gagal.append({"sumber_id": sumber_id, "error": str(exc)})
            append_ingest_log(
                catalog,
                sumber_id=sumber_id,
                namespace=ns,
                tabel=tabel,
                sha256="",
                baris=0,
                status="gagal",
                pesan=str(exc),
            )

    return {
        "status": "ok" if not gagal else "parsial",
        "diperbarui": diperbarui,
        "dilewati": dilewati,
        "gagal": gagal,
        "baris_total": baris_total,
    }


# ── Sinkronisasi JSON fallback di repo ───────────────────────────────────────


def _tulis_sekunder(path: Path, mirror: Path | None, meta: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    payload = {**meta, "rows": rows}
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if mirror is not None and mirror.parent.is_dir():
        mirror.write_text(text, encoding="utf-8")


def sync_repo_files(root: str | os.PathLike[str] | None = None, client: BpsClient | None = None) -> dict[str, int]:
    """Perbarui berkas JSON fallback BPS di repo langsung dari WebAPI BPS."""
    from .sources import _akar

    base = _akar(root)
    if client is None:
        client = BpsClient()
    if not client.configured:
        raise BpsError("BPS_API_KEY wajib diset untuk --sync-repo")

    wisnus_rows = client.fetch_wisnus_kota_tujuan()
    wisman_rows = client.fetch_wisman_pintu_masuk()
    tpk_rows = client.fetch_hotel_tpk()

    wisnus_min, wisnus_max = wisnus_rows[0]["periode"], wisnus_rows[-1]["periode"]
    _tulis_sekunder(
        base / "data/sekunder/wisnus-perjalanan-per-kota-tujuan.json",
        base / "platform-v2/data/wisnus-perjalanan-per-kota-tujuan.json",
        {
            "slug": "wisnus-perjalanan-per-kota-tujuan",
            "title": "Jumlah Perjalanan Wisatawan Nusantara Menurut Kabupaten/Kota Tujuan di DKI Jakarta",
            "description": (
                f"Perjalanan wisatawan nusantara bulanan menurut kabupaten/kota TUJUAN di DKI Jakarta "
                f"(mobile positioning data). Sumber: WebAPI BPS Provinsi DKI Jakarta (var 1330). "
                f"Cakupan {wisnus_min} s.d. {wisnus_max}."
            ),
            "columns": [
                {"key": "tahun", "label": "Tahun", "type": "number"},
                {"key": "bulan", "label": "Bulan", "type": "number"},
                {"key": "periode", "label": "Periode", "type": "text"},
                {"key": "kota_tujuan", "label": "Kabupaten/Kota Tujuan", "type": "text"},
                {"key": "jumlah_perjalanan", "label": "Jumlah Perjalanan", "type": "number"},
            ],
        },
        wisnus_rows,
    )

    wisman_min, wisman_max = wisman_rows[0]["periode"], wisman_rows[-1]["periode"]
    _tulis_sekunder(
        base / "data/sekunder/wisman-per-pintu-masuk-bulanan-bps.json",
        base / "platform-v2/data/wisman-per-pintu-masuk-bulanan-bps.json",
        {
            "slug": "wisman-per-pintu-masuk-bulanan-bps",
            "title": "Wisatawan Mancanegara ke DKI Jakarta Menurut Pintu Masuk dan Bulan (BPS)",
            "description": (
                f"Kunjungan wisman bulanan menurut pintu masuk dari WebAPI BPS: "
                f"3 pintu DKI (Soekarno-Hatta, Halim Perdana Kusuma, Tanjung Priok; BPS DKI var 238) "
                f"dilengkapi Soekarno-Hatta (BPS Pusat var 1150) untuk tahun terbaru. "
                f"Cakupan {wisman_min} s.d. {wisman_max}."
            ),
            "columns": [
                {"key": "tahun", "label": "Tahun", "type": "number"},
                {"key": "bulan", "label": "Bulan", "type": "number"},
                {"key": "periode", "label": "Periode", "type": "text"},
                {"key": "pintu_masuk", "label": "Pintu Masuk", "type": "text"},
                {"key": "jumlah_kunjungan", "label": "Jumlah Kunjungan", "type": "number"},
            ],
        },
        wisman_rows,
    )

    tpk_path = base / "data/statis/hotel-tpk.json"
    tpk_path.write_text(json.dumps(tpk_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "wisnus": len(wisnus_rows),
        "wisman_pintu": len(wisman_rows),
        "hotel_tpk": len(tpk_rows),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Ingest otomatis WebAPI BPS")
    ap.add_argument(
        "--sync-repo",
        action="store_true",
        help="Perbarui berkas JSON fallback di repo (data/sekunder & data/statis) tanpa Iceberg",
    )
    args = ap.parse_args(argv)
    if args.sync_repo:
        res = sync_repo_files()
        print(json.dumps(res, indent=2))
        return 0
    res = ingest_bps()
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 1 if res.get("gagal") else 0


if __name__ == "__main__":
    sys.exit(main())
