"""SQL fitur indikator — delegasi ke `shared/queries.readiness_mart` (Fase 2.1.7).

Metadata & kesiapan dibaca dari `gold.mart_gci_gpci_readiness`; tidak ada lagi
`bronze_file.*`. Pemetaan kolom mart → bentuk lama ada di
`shared/indikator_sumber.py` dan `features/indikator/pemilihan.readiness_mart`.
"""

from __future__ import annotations

from data_api.shared import queries as sq
from data_api.shared.konteks import Konteks

Baris = list[dict]


def indikator(k: Konteks) -> Baris:
    return k.cache.ambil(
        ("indikator", "mart", "indikator"), k.konf.cache_ttl_default, lambda: sq.readiness_mart(k, "indikator")
    )


def benchmark(k: Konteks) -> Baris:
    return k.cache.ambil(
        ("indikator", "mart", "benchmark"), k.konf.cache_ttl_default, lambda: sq.readiness_mart(k, "benchmark")
    )


def kearney(k: Konteks) -> Baris:
    return k.cache.ambil(
        ("indikator", "mart", "kearney"), k.konf.cache_ttl_default, lambda: sq.readiness_mart(k, "kearney")
    )
