"""Batas biaya Jakpar AI per klien token (SPEC §3.3, J-1).

- serentak: paling banyak `AI_MAKS_SERENTAK` percakapan berjalan, di kedua mode (beban ClickHouse
  tetap di server kita);
- harian: paling banyak `AI_MAKS_HARIAN` pertanyaan per hari WIB, hanya mode `dataapi` (tagihan LLM
  milik kita).

Penghitung di memori proses (satu worker uvicorn). Restart mengenolkan hitungan hari itu; diterima.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import date, datetime

from data_api.shared.respons import WIB

from .galat import AiSibuk, KuotaAiHabis
from .models import ModeLlm


def hari_wib() -> date:
    return datetime.now(WIB).date()


class Pembatas:
    def __init__(self, maks_serentak: int, maks_harian: int, hari: Callable[[], date] = hari_wib):
        self._maks_serentak = maks_serentak
        self._maks_harian = maks_harian
        self._hari = hari
        self._kunci = threading.Lock()
        self._jalan: dict[str, int] = {}
        self._harian: dict[str, tuple[date, int]] = {}

    def masuk(self, klien: str, mode: ModeLlm) -> None:
        """Ambil satu slot; lempar 429 bila penuh. Pasangannya `keluar`."""
        with self._kunci:
            if self._jalan.get(klien, 0) >= self._maks_serentak:
                raise AiSibuk("Terlalu banyak percakapan Jakpar AI berjalan bersamaan; coba lagi sebentar lagi")
            if mode == "dataapi":
                hari = self._hari()
                tanggal, n = self._harian.get(klien, (hari, 0))
                n = n if tanggal == hari else 0
                if n >= self._maks_harian:
                    raise KuotaAiHabis("kuota harian Jakpar AI habis")
                self._harian[klien] = (hari, n + 1)
            self._jalan[klien] = self._jalan.get(klien, 0) + 1

    def keluar(self, klien: str) -> None:
        with self._kunci:
            self._jalan[klien] -= 1
