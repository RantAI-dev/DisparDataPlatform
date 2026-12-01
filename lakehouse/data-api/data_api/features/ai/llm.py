"""Klien LLM OpenAI-compatible (`/chat/completions`), port `platform-v2/lib/ai/llm.ts`.

Mode `dataapi` memakai `LLM_URL`/`LLM_MODEL`/`LLM_KEY` dari env (bawaan: langganan OpenCode Go +
DeepSeek V4.1 Flash, sama dengan v2). Go mewajibkan header `x-opencode-session` (stabil per
percakapan) dan User-Agent yang menamai klien. Mode `mandiri` memakai URL, model, dan kunci dari
header request (SPEC §3.5): header sesi tidak dikirim dan koneksi dibuat lewat transport ber-IP
terpatok dari `mandiri.py`.

Kunci hanya hidup di objek `KonfigLlm` satu request: tidak ikut `repr`, tidak dicatat, dan disaring
dari setiap pesan galat.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

USER_AGENT = "dispar-atlas/1.0 (+https://dispar.rantai.dev)"
KODE_ULANG = frozenset({408, 409, 429, 500, 502, 503, 504})
JEDA_ULANG = (1.5, 4.0)
# v2 (fetch Node) tanpa batas waktu sendiri; route-nya dibatasi 300 dtk.
BATAS_WAKTU = httpx.Timeout(300.0, connect=10.0)
TERSAMAR = "[kunci disembunyikan]"


class Dibatalkan(Exception):
    """Klien memutus koneksi; loop agen berhenti tanpa event galat."""


class GalatLlm(Exception):
    """Panggilan LLM gagal. Pesannya sudah bebas kunci."""


@dataclass(frozen=True)
class KonfigLlm:
    url: str
    model: str
    kunci: str = field(repr=False)
    mode: Literal["dataapi", "mandiri"]


@dataclass
class BalasanLlm:
    content: str
    reasoning: str
    tool_calls: list[dict[str, Any]]
    usage: dict[str, Any] | None = None


def saring_kunci(teks: str, kunci: str) -> str:
    return teks.replace(kunci, TERSAMAR) if kunci else teks


def _basis36(n: int) -> str:
    angka = "0123456789abcdefghijklmnopqrstuvwxyz"
    hasil = ""
    while True:
        n, sisa = divmod(n, 36)
        hasil = angka[sisa] + hasil
        if not n:
            return hasil


def _pisah_think(teks: str) -> tuple[str, str]:
    """Pisahkan blok <think>…</think> dari jawaban."""
    bagian: list[str] = []

    def ambil(m: re.Match[str]) -> str:
        bagian.append(m[1].strip())
        return ""

    isi = re.sub(r"<think>([\s\S]*?)</think>", ambil, teks, flags=re.I)
    return isi.strip(), "\n".join(bagian)


def _cek_batal(batal: threading.Event | None) -> None:
    if batal is not None and batal.is_set():
        raise Dibatalkan


class KlienLlm:
    def __init__(self, konf: KonfigLlm, transport: httpx.BaseTransport | None = None):
        self.konf = konf
        self._http = httpx.Client(transport=transport, timeout=BATAS_WAKTU, follow_redirects=False)

    def tutup(self) -> None:
        self._http.close()

    def _tidur(self, detik: float, batal: threading.Event | None) -> None:
        if batal is None:
            time.sleep(detik)
        elif batal.wait(detik):
            raise Dibatalkan

    def _header(self, sesi: str | None) -> dict[str, str]:
        h = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.konf.kunci}",
            "User-Agent": USER_AGENT,
        }
        if self.konf.mode == "dataapi":
            h["x-opencode-session"] = sesi or f"atlas-{_basis36(int(time.time() * 1000))}"
        return h

    def _kirim(self, isi: dict[str, Any], batal: threading.Event | None, sesi: str | None) -> dict[str, Any]:
        galat = ""
        for percobaan in range(len(JEDA_ULANG) + 1):
            _cek_batal(batal)
            try:
                res = self._http.post(f"{self.konf.url}/chat/completions", json=isi, headers=self._header(sesi))
            except httpx.HTTPError as e:
                _cek_batal(batal)
                galat = str(e) or type(e).__name__
                if percobaan < len(JEDA_ULANG):
                    self._tidur(JEDA_ULANG[percobaan], batal)
                continue
            if res.is_success:
                return res.json()
            galat = f"LLM {res.status_code}: {res.text[:300]}"
            if res.status_code not in KODE_ULANG or percobaan >= len(JEDA_ULANG):
                break
            self._tidur(JEDA_ULANG[percobaan], batal)
        raise GalatLlm(saring_kunci(galat, self.konf.kunci))

    def chat_dengan_tools(
        self,
        pesan: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        batal: threading.Event | None = None,
        sesi: str | None = None,
        suhu: float = 0.2,
        maks_token: int = 4096,
    ) -> BalasanLlm:
        """Satu putaran chat dengan tool calling."""
        isi: dict[str, Any] = {"model": self.konf.model, "messages": pesan}
        if tools:
            isi |= {"tools": tools, "tool_choice": "auto"}
        isi |= {"temperature": suhu, "max_tokens": maks_token, "stream": False}
        json_ = self._kirim(isi, batal, sesi)
        choices = json_.get("choices") if isinstance(json_, dict) else None
        msg = choices[0].get("message") if isinstance(choices, list) and choices else None
        if not isinstance(msg, dict):
            raise GalatLlm("LLM tidak mengembalikan pesan")
        content, reasoning = _pisah_think(msg["content"] if isinstance(msg.get("content"), str) else "")
        rc = msg["reasoning_content"] if isinstance(msg.get("reasoning_content"), str) else ""
        tool_calls = msg.get("tool_calls")
        tool_calls = (
            [
                t
                for t in tool_calls
                if isinstance(t, dict) and isinstance(t.get("function"), dict) and t["function"].get("name")
            ]
            if isinstance(tool_calls, list)
            else []
        )
        return BalasanLlm(
            content=content,
            reasoning="\n".join(x for x in (rc, reasoning) if x),
            tool_calls=tool_calls,
            usage=json_.get("usage"),
        )
