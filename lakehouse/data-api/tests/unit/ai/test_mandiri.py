"""Mode `mandiri` dan pengaman SSRF (plan A6, SPEC §3.5)."""

from __future__ import annotations

import json
import logging
import socket

import httpx
import pytest
from fastapi.testclient import TestClient

from data_api.features.ai import mandiri
from data_api.features.ai.galat import AiMandiriDitolak, LlmHeaderTidakLengkap, LlmUrlDitolak
from data_api.main import buat_app
from data_api.shared.konfigurasi import muat
from tests.conftest import TOKEN, hash_token
from tests.kontrak import validasi
from tests.palsu_ai import IP_PUBLIK, ChPalsuAi, LlmHttpPalsu, balasan_llm, ndjson, pasang_llm

TOKEN_DISPAR = "rahasia-dispar-server"
KUNCI_DINAS = "sk-kunci-milik-dinas-555"
KUNCI_KITA = "sk-kunci-dataapi-111"
TANYA = {"mode": "ask", "messages": [{"role": "user", "content": "Berapa wisman 2025?"}]}
HEADER = {"X-LLM-URL": "https://llm.dinas.go.id/v1/", "X-LLM-Model": "model-dinas", "X-LLM-Key": KUNCI_DINAS}


def konf(**env):
    return muat(
        {
            "DATA_API_TOKENS": f"portal:{hash_token(TOKEN)},dispar-server:{hash_token(TOKEN_DISPAR)}",
            "LLM_KEY": KUNCI_KITA,
            "AI_KLIEN_MANDIRI": "dispar-server",
            **env,
        }
    )


@pytest.fixture
def llm(monkeypatch) -> LlmHttpPalsu:
    palsu = LlmHttpPalsu(balasan_llm("Jawaban dari LLM Dinas"))
    pasang_llm(monkeypatch, palsu)
    return palsu


def klien(token=TOKEN_DISPAR, **env) -> TestClient:
    ch = ChPalsuAi()
    return TestClient(buat_app(konf(**env), ch), headers={"Authorization": f"Bearer {token}"})


# ---------- pemilihan mode dari header ----------


def test_tanpa_header_mode_dataapi():
    k = mandiri.konfigurasi_llm({}, konf(), "portal")
    assert (k.url, k.model, k.kunci, k.mode) == (
        "https://opencode.ai/inference/go/openai/v1",
        "deepseek-v4.1-flash",
        KUNCI_KITA,
        "dataapi",
    )
    assert mandiri.konfigurasi_llm({"x-llm-url": "  "}, konf(), "portal").mode == "dataapi"


def test_tiga_header_mode_mandiri():
    k = mandiri.konfigurasi_llm({h.lower(): v for h, v in HEADER.items()}, konf(), "dispar-server")
    assert (k.url, k.model, k.kunci, k.mode) == ("https://llm.dinas.go.id/v1", "model-dinas", KUNCI_DINAS, "mandiri")
    assert KUNCI_DINAS not in repr(k)


@pytest.mark.parametrize(
    "header", [{"x-llm-key": "k"}, {"x-llm-url": "https://x", "x-llm-model": "m", "x-llm-key": "k"}]
)
def test_klien_tak_terdaftar_403(header):
    with pytest.raises(AiMandiriDitolak):
        mandiri.konfigurasi_llm(header, konf(), "portal")


@pytest.mark.parametrize("header", [{"x-llm-key": "k"}, {"x-llm-url": "https://x", "x-llm-model": "m"}])
def test_header_sebagian_400(header):
    with pytest.raises(LlmHeaderTidakLengkap):
        mandiri.konfigurasi_llm(header, konf(), "dispar-server")


# ---------- SSRF ----------


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.18.148", "169.254.169.254", "100.64.0.1", "100.127.255.254",
        "0.0.0.0", "224.0.0.1", "240.0.0.1", "255.255.255.255", "198.18.0.1",
        "::1", "::", "fc00::1", "fd12:3456::1", "fe80::1", "fe80::1%eth0", "ff02::1",
        "::ffff:10.0.0.1", "::ffff:127.0.0.1", "64:ff9b::a00:1", "2002:c0a8:0101::1", "2001:db8::1",
    ],
)  # fmt: skip
def test_alamat_bukan_publik(ip):
    assert not mandiri.alamat_publik(ip)


@pytest.mark.parametrize("ip", [IP_PUBLIK, "1.1.1.1", "2606:4700:4700::1111", "::ffff:8.8.8.8"])
def test_alamat_publik(ip):
    assert mandiri.alamat_publik(ip)


def resolver(*alamat):
    return lambda host, port: list(alamat)


@pytest.mark.parametrize(
    ("url", "alamat"),
    [
        ("http://llm.dinas.go.id/v1", [IP_PUBLIK]),
        ("ftp://llm.dinas.go.id", [IP_PUBLIK]),
        ("bukan url", [IP_PUBLIK]),
        ("https://127.0.0.1/v1", ["127.0.0.1"]),
        ("https://10.0.0.5/v1", ["10.0.0.5"]),
        ("https://192.168.18.148:9443/v1", ["192.168.18.148"]),
        ("https://169.254.169.254/latest", ["169.254.169.254"]),
        ("https://100.64.0.1/v1", ["100.64.0.1"]),
        ("https://[::1]/v1", ["::1"]),
        ("https://[fc00::1]/v1", ["fc00::1"]),
        ("https://internal.contoh.id/v1", ["10.20.30.40"]),
        ("https://campur.contoh.id/v1", [IP_PUBLIK, "192.168.1.1"]),
        ("https://kosong.contoh.id/v1", []),
    ],
)
def test_url_ditolak(url, alamat):
    with pytest.raises(LlmUrlDitolak):
        mandiri.periksa_url(url, resolver(*alamat))


def test_url_tak_ter_resolve_ditolak():
    def gagal(host, port):
        raise socket.gaierror("tidak dikenal")

    with pytest.raises(LlmUrlDitolak, match="URL LLM ditolak"):
        mandiri.periksa_url("https://tidak-ada.contoh.id", gagal)


def test_url_publik_dipatok_ke_ip_terperiksa():
    dicari = []
    assert mandiri.periksa_url(
        "https://llm.dinas.go.id:8443/v1", lambda h, p: dicari.append((h, p)) or [IP_PUBLIK]
    ) == (
        "llm.dinas.go.id",
        IP_PUBLIK,
    )
    assert dicari == [("llm.dinas.go.id", 8443)]


def test_transport_terpatok_host_dan_sni():
    tercatat = []
    dasar = httpx.MockTransport(lambda req: tercatat.append(req) or httpx.Response(200, json={}))
    with httpx.Client(transport=mandiri.TransportTerpatok("llm.dinas.go.id", "2606:4700::1", dasar)) as c:
        c.post("https://llm.dinas.go.id/v1/chat/completions")
        with pytest.raises(httpx.ConnectError):
            c.get("https://lain.contoh.id/")
    req = tercatat[0]
    assert str(req.url) == "https://[2606:4700::1]/v1/chat/completions"
    assert req.headers["host"] == "llm.dinas.go.id"
    assert req.extensions["sni_hostname"] == "llm.dinas.go.id"
    assert len(tercatat) == 1


# ---------- ujung ke ujung lewat router ----------


def test_llm_palsu_menerima_url_model_kunci_dari_header(llm):
    with klien() as c:
        r = c.post("/v1/ai/chat", json={**TANYA, "session": "sesi-1"}, headers=HEADER)
    assert r.status_code == 200 and ndjson(r.text)[-1]["type"] == "done"
    req = llm.request[0]
    assert str(req.url) == f"https://{IP_PUBLIK}/v1/chat/completions"
    assert req.headers["host"] == "llm.dinas.go.id" and req.extensions["sni_hostname"] == "llm.dinas.go.id"
    assert req.headers["authorization"] == f"Bearer {KUNCI_DINAS}"
    assert json.loads(req.content)["model"] == "model-dinas"
    assert "x-opencode-session" not in req.headers


def test_router_403_dan_400(llm):
    with klien(token=TOKEN) as c:
        r = c.post("/v1/ai/chat", json=TANYA, headers=HEADER)
        assert r.status_code == 403 and r.json()["error"]["code"] == "AI_MANDIRI_DITOLAK"
        validasi("/v1/ai/chat", "post", 403, r.json())
        assert c.get("/v1/ai/status", headers=HEADER).status_code == 403
    with klien() as c:
        r = c.post("/v1/ai/chat", json=TANYA, headers={"X-LLM-Key": KUNCI_DINAS})
        assert r.status_code == 400 and r.json()["error"]["code"] == "LLM_HEADER_TIDAK_LENGKAP"
        validasi("/v1/ai/chat", "post", 400, r.json())
        assert c.get("/v1/ai/status", headers={"X-LLM-Model": "m"}).status_code == 400
    assert llm.request == []


@pytest.mark.parametrize(
    ("url", "alamat"),
    [
        ("http://llm.dinas.go.id/v1", IP_PUBLIK),
        ("https://127.0.0.1/v1", "127.0.0.1"),
        ("https://10.0.0.1/v1", "10.0.0.1"),
        ("https://192.168.1.10/v1", "192.168.1.10"),
        ("https://169.254.169.254/v1", "169.254.169.254"),
        ("https://100.64.1.1/v1", "100.64.1.1"),
        ("https://[::1]/v1", "::1"),
        ("https://[fc00::1]/v1", "fc00::1"),
        ("https://internal.dinas.go.id/v1", "192.168.18.148"),
    ],
)
def test_router_url_ditolak(monkeypatch, llm, url, alamat):
    monkeypatch.setattr(mandiri, "resolve_dns", lambda host, port: [alamat])
    with klien() as c:
        r = c.post("/v1/ai/chat", json=TANYA, headers={**HEADER, "X-LLM-URL": url})
    assert r.status_code == 400 and r.json()["error"]["code"] == "LLM_URL_DITOLAK"
    validasi("/v1/ai/chat", "post", 400, r.json())
    assert llm.request == []


def test_redirect_tidak_diikuti(monkeypatch):
    llm = LlmHttpPalsu(httpx.Response(302, headers={"location": "https://10.0.0.1/rahasia"}, text="pindah"))
    pasang_llm(monkeypatch, llm)
    with klien() as c:
        r = c.post("/v1/ai/chat", json=TANYA, headers=HEADER)
    assert ndjson(r.text)[-1] == {"type": "error", "message": "LLM 302: pindah"}
    assert len(llm.request) == 1


def test_kuota_harian_tidak_berlaku_di_mandiri(llm):
    with klien(AI_MAKS_HARIAN="1") as c:
        assert [c.post("/v1/ai/chat", json=TANYA, headers=HEADER).status_code for _ in range(3)] == [200] * 3
        assert c.post("/v1/ai/chat", json=TANYA).status_code == 200
        assert c.post("/v1/ai/chat", json=TANYA).json()["error"]["code"] == "KUOTA_AI_HABIS"


def test_serentak_berlaku_di_mandiri(llm):
    from data_api.features.ai import router

    with klien(AI_MAKS_SERENTAK="1") as c:
        router._pembatas(c.app).masuk("dispar-server", "dataapi")
        assert c.post("/v1/ai/chat", json=TANYA, headers=HEADER).json()["error"]["code"] == "AI_SIBUK"


def test_status_mandiri_tanpa_memanggil_llm(monkeypatch, llm):
    monkeypatch.setattr(mandiri, "resolve_dns", lambda host, port: pytest.fail("status tidak boleh resolve DNS"))
    with klien() as c:
        r = c.get("/v1/ai/status", headers=HEADER)
    assert r.status_code == 200
    validasi("/v1/ai/status", "get", 200, r.json())
    assert r.json()["data"] == {"model": "model-dinas", "configured": True, "mode": "mandiri"}
    assert KUNCI_DINAS not in r.text and llm.request == []


def test_kunci_tidak_di_log_maupun_event(monkeypatch, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    llm = LlmHttpPalsu(httpx.Response(401, text=f"kunci {KUNCI_DINAS} tidak sah"))
    pasang_llm(monkeypatch, llm)
    with klien() as c:
        r = c.post("/v1/ai/chat", json=TANYA, headers=HEADER)
        c.get("/v1/ai/status", headers=HEADER)
        c.post("/v1/ai/chat", json=TANYA, headers={**HEADER, "X-LLM-URL": "http://x.id"})
    galat = ndjson(r.text)[-1]
    assert (
        galat["type"] == "error" and KUNCI_DINAS not in galat["message"] and "[kunci disembunyikan]" in galat["message"]
    )
    keluar = capsys.readouterr()
    for teks in (caplog.text, keluar.out, keluar.err, r.text):
        assert KUNCI_DINAS not in teks
        assert "llm.dinas.go.id" not in teks  # header X-LLM-* tidak dicatat sama sekali
    # log akses tetap ada, hanya tanpa header
    assert '"path": "/v1/ai/chat"' in keluar.out and '"klien": "dispar-server"' in keluar.out
