"""Mode `mandiri` (SPEC §3.5): LLM dan kunci milik klien, dikirim per request lewat header.

`X-LLM-URL`, `X-LLM-Model`, `X-LLM-Key`: ketiganya ada → mode `mandiri` (hanya klien di
`AI_KLIEN_MANDIRI`); tidak ada satu pun → mode `dataapi`; sebagian → 400.

Pengaman SSRF: server 148 ada di jaringan kantor, jadi URL dari klien wajib `https` dan SETIAP alamat
hasil resolusi DNS harus publik. Koneksi lalu dibuat ke alamat yang sudah diperiksa itu (IP dipatok,
header Host dan SNI tetap nama host, sertifikat tetap diverifikasi untuk nama host), sehingga DNS
rebinding tidak bisa mengalihkannya. Redirect tidak diikuti (`KlienLlm`).
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Mapping

import httpx

from data_api.shared.konfigurasi import Konfigurasi

from .galat import AiMandiriDitolak, LlmHeaderTidakLengkap, LlmUrlDitolak
from .llm import KonfigLlm

HEADER = ("x-llm-url", "x-llm-model", "x-llm-key")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")

Resolver = Callable[[str, int], list[str]]

# Transport yang benar-benar membuka koneksi; diganti `httpx.MockTransport` di tes.
buat_transport_dasar: Callable[[], httpx.BaseTransport] = httpx.HTTPTransport


def konfigurasi_llm(header: Mapping[str, str], konf: Konfigurasi, klien: str) -> KonfigLlm:
    """Pilih mode dari header request. Kunci dari header hanya hidup di objek hasil."""
    nilai = [(header.get(h) or "").strip() for h in HEADER]
    jumlah = sum(1 for v in nilai if v)
    if not jumlah:
        return KonfigLlm(konf.llm_url, konf.llm_model, konf.llm_key, "dataapi")
    if klien not in konf.ai_klien_mandiri:
        raise AiMandiriDitolak("Klien ini tidak boleh memakai LLM sendiri (header X-LLM-*)")
    if jumlah < len(HEADER):
        raise LlmHeaderTidakLengkap("Header X-LLM-URL, X-LLM-Model, dan X-LLM-Key harus dikirim bersama")
    url, model, kunci = nilai
    return KonfigLlm(url.rstrip("/"), model, kunci, "mandiri")


def resolve_dns(host: str, port: int) -> list[str]:
    return list(dict.fromkeys(info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))


def alamat_publik(alamat: str) -> bool:
    ip = ipaddress.ip_address(alamat.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address):
        # Alamat IPv6 yang membawa IPv4 dinilai dari IPv4-nya.
        tertanam = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if tertanam is None and ip in _NAT64:
            tertanam = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if tertanam is not None:
            return alamat_publik(str(tertanam))
    return ip.is_global and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or ip in ipaddress.ip_network("100.64.0.0/10")
    )


def periksa_url(url: str, resolver: Resolver | None = None) -> tuple[str, str]:
    """Kembalikan (nama host, IP terperiksa) atau lempar 400 `LLM_URL_DITOLAK`."""
    try:
        u = httpx.URL(url)
    except httpx.InvalidURL:
        raise LlmUrlDitolak("URL LLM ditolak", "URL tidak sah") from None
    if u.scheme != "https":
        raise LlmUrlDitolak("URL LLM ditolak", "URL wajib https")
    if not u.host:
        raise LlmUrlDitolak("URL LLM ditolak", "URL tanpa nama host")
    try:
        alamat = (resolver or resolve_dns)(u.host, u.port or 443)
    except (OSError, UnicodeError):
        raise LlmUrlDitolak("URL LLM ditolak", "nama host tidak dapat di-resolve") from None
    if not alamat or not all(alamat_publik(a) for a in alamat):
        raise LlmUrlDitolak("URL LLM ditolak", "nama host mengarah ke alamat yang bukan publik")
    return u.host, alamat[0]


class TransportTerpatok(httpx.BaseTransport):
    """Kirim ke IP yang sudah diperiksa; header Host dan SNI tetap nama host aslinya."""

    def __init__(self, host: str, ip: str, dasar: httpx.BaseTransport | None = None):
        self._host = host
        self._ip = ip
        self._dasar = dasar or buat_transport_dasar()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.host != self._host:
            raise httpx.ConnectError("host di luar URL LLM yang sudah diperiksa", request=request)
        request.url = request.url.copy_with(host=self._ip)
        request.extensions = {**request.extensions, "sni_hostname": self._host}
        return self._dasar.handle_request(request)

    def close(self) -> None:
        self._dasar.close()


def transport_aman(url: str, resolver: Resolver | None = None) -> TransportTerpatok:
    host, ip = periksa_url(url, resolver)
    return TransportTerpatok(host, ip)
