"""Daftar indikator GCI/GPCI (dipakai beranda, indikator, dan pariwisata).

Fase 2.1.7 Medallion: produksi membaca `gold.mart_gci_gpci_readiness` (cakupan
`indikator`), hasil pre-compute pipeline. Tidak ada lagi pembacaan
`lake.bronze_file.gci_gpci_indicators` dari app. Selama salinan Bronze masih basi
(panggung), berkas JSON lewat env `INDIKATOR_BERKAS` tetap boleh; env itu ditolak
saat start bila `DATA_API_ENV=produksi` (lihat `konfigurasi.py`).

Bentuk keluaran sama dengan `data/gci-gpci-indicators.json`: kunci camelCase,
`dataAvailable` boolean, `match` list, `officialNo` int (hanya bila ada).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import queries as sq
from .konteks import Konteks


def _dari_mart(r: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "framework": r["framework"],
        "dimension": r["dimensi"],
        "group": r["grup"],
        "code": r["kode"],
        "name": r["nama"],
        "definition": r["definisi"],
        "owner": r["pemilik"],
        "dataAvailable": bool(r["data_tersedia"]),
        "draftReadiness": r["draft_readiness"],
        "match": json.loads(r["match"]) if r.get("match") else [],
        "measure": r.get("measure") or None,
        "note": r.get("catatan") or "",
    }
    if r.get("official_no") not in (None, ""):
        out["officialNo"] = int(r["official_no"])
    return out


def daftar(k: Konteks) -> list[dict[str, Any]]:
    def buat() -> list[dict[str, Any]]:
        if k.konf.indikator_berkas:
            return json.loads(Path(k.konf.indikator_berkas).read_text(encoding="utf-8"))
        return [_dari_mart(r) for r in sq.readiness_mart(k, "indikator")]

    return k.cache.ambil(("indikator", "daftar"), k.konf.cache_ttl_default, buat)


def punya_official_no(k: Konteks) -> bool:
    """Pemeriksaan start produksi: mart sudah memuat `officialNo`."""
    return any("officialNo" in r for r in daftar(k))
