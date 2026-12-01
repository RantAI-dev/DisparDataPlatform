"""Endpoint Jakpar AI (plans/2026-12-01-portal-jakpar-ai-SPEC.md §3.2), port `platform-v2/app/api/ai/chat/route.ts`.

`POST /v1/ai/chat` mengalirkan NDJSON: satu event agen per baris, `{"type":"ping"}` tiap 15 detik
(Cloudflare memutus koneksi yang diam > 100 detik), galat sesudah aliran dimulai menjadi
`{"type":"error"}`. Agen berjalan di thread pekerja; klien memutus → `batal` di-set dan agen berhenti
sebelum panggilan LLM atau query berikutnya.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import StreamingResponse

from data_api.shared.errors import InvalidParam
from data_api.shared.konteks import Konteks, ambil_konteks
from data_api.shared.respons import Amplop, sukses

from . import agen, mandiri, models
from .batas import Pembatas
from .galat import AiTidakDikonfigurasi
from .llm import Dibatalkan, KlienLlm, saring_kunci
from .models import ModeAi, PesanRiwayat

log = logging.getLogger("data_api.ai")

router = APIRouter(tags=["ai"])

KonteksDep = Annotated[Konteks, Depends(ambil_konteks)]

PING_DETIK = 15.0
_SELESAI = object()


def validasi_body(isi: Any) -> tuple[ModeAi, list[PesanRiwayat], str | None]:
    """Sama dengan v2: pesan tak sah dibuang, `content` ≤ 4.000 karakter, `queries` ≤ 4 (tiap entri juga
    dipotong 4.000 karakter, tambahan portal)."""
    if not isinstance(isi, dict):
        isi = {}
    mode: ModeAi = "bi" if isi.get("mode") == "bi" else "ask"
    riwayat: list[PesanRiwayat] = []
    for m in isi.get("messages") if isinstance(isi.get("messages"), list) else []:
        if (
            not isinstance(m, dict)
            or m.get("role") not in ("user", "assistant")
            or not isinstance(m.get("content"), str)
        ):
            continue
        q = m.get("queries")
        queries = (
            [(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False))[:4000] for x in q[:4]]
            if isinstance(q, list)
            else None
        )
        riwayat.append(PesanRiwayat(m["role"], m["content"][:4000], queries))
    if not riwayat or riwayat[-1].role != "user" or not riwayat[-1].content.strip():
        raise InvalidParam("Pesan terakhir harus pertanyaan user")
    # ID sesi dari browser (satu per percakapan); dibersihkan supaya aman jadi header.
    sesi = isi.get("session")
    sesi = re.sub(r"[^\w-]", "", sesi, flags=re.ASCII)[:64] if isinstance(sesi, str) else None
    return mode, riwayat, sesi


def _pembatas(app: FastAPI) -> Pembatas:
    p = getattr(app.state, "ai_pembatas", None)
    if p is None:
        konf = app.state.konf
        p = app.state.ai_pembatas = Pembatas(konf.ai_maks_serentak, konf.ai_maks_harian)
    return p


@router.get("/ai/status", response_model=Amplop[models.StatusAi])
def status(request: Request, k: KonteksDep):
    """Info model untuk UI, tanpa kunci. Mode `mandiri` tidak menguji LLM-nya."""
    konf = mandiri.konfigurasi_llm(request.headers, k.konf, request.state.klien)
    return sukses({"model": konf.model, "configured": bool(konf.kunci), "mode": konf.mode}, k.rid, [])


async def _aliran(antrian: asyncio.Queue, batal: threading.Event):
    loop = asyncio.get_running_loop()
    ping_berikut = loop.time() + PING_DETIK
    try:
        while True:
            try:
                ev = await asyncio.wait_for(antrian.get(), timeout=max(0.0, ping_berikut - loop.time()))
            except TimeoutError:
                ping_berikut += PING_DETIK
                yield b'{"type":"ping"}\n'
                continue
            if ev is _SELESAI:
                return
            yield (json.dumps(ev, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    finally:
        # Selesai normal, atau klien memutus (generator dibatalkan/ditutup): agen berhenti.
        batal.set()


@router.post("/ai/chat", response_class=StreamingResponse)
async def chat(request: Request, k: KonteksDep):
    """POST {mode, messages, session?} → NDJSON, diakhiri `done` atau `error`."""
    try:
        isi = await request.json()
    except ValueError:
        raise InvalidParam("Body harus JSON {mode, messages}") from None
    mode, riwayat, sesi = validasi_body(isi)
    klien: str = request.state.klien
    konf_llm = mandiri.konfigurasi_llm(request.headers, k.konf, klien)
    transport = None
    if konf_llm.mode == "mandiri":
        transport = await asyncio.to_thread(mandiri.transport_aman, konf_llm.url)
    elif not konf_llm.kunci:
        raise AiTidakDikonfigurasi("Jakpar AI belum dikonfigurasi di Data API")
    pembatas = _pembatas(request.app)
    pembatas.masuk(klien, konf_llm.mode)
    try:
        llm = KlienLlm(konf_llm, transport)
    except BaseException:
        pembatas.keluar(klien)  # slot dikembalikan; biasanya dikembalikan thread pekerja
        raise

    loop = asyncio.get_running_loop()
    antrian: asyncio.Queue = asyncio.Queue()
    batal = threading.Event()

    def kirim(ev: Any) -> None:
        try:
            loop.call_soon_threadsafe(antrian.put_nowait, ev)
        except RuntimeError:
            pass  # event loop sudah ditutup (server berhenti)

    def kerja() -> None:
        try:
            agen.jalankan(k, mode, riwayat, llm, kirim, batal, sesi)
        except Dibatalkan:
            pass
        except Exception as e:
            log.warning("agen Jakpar AI gagal: %s", type(e).__name__)
            kirim({"type": "error", "message": saring_kunci(str(e) or type(e).__name__, konf_llm.kunci)})
        finally:
            llm.tutup()
            pembatas.keluar(klien)
            kirim(_SELESAI)

    try:
        threading.Thread(target=kerja, name="jakpar-ai", daemon=True).start()
    except BaseException:
        llm.tutup()
        pembatas.keluar(klien)
        raise
    return StreamingResponse(
        _aliran(antrian, batal),
        media_type="application/x-ndjson; charset=utf-8",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
