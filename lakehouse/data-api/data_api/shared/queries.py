"""SQL milik `shared/` (katalog lake, hitungan, daftar tabel, mart Gold).

Teks SQL disalin dari platform-v2 `lib/ch/store.ts` agar perilakunya sama, termasuk keanehannya.
Nama tabel tidak pernah berasal dari input pengguna: hanya dari metadata server atau konstanta
kode, dan selalu lolos `IDENT` (pola `app/api/spatial/route.ts`).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .konteks import Konteks

IDENT = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

META = "lake.`bronze_meta.dataset_catalog`"
META_SEC = "lake.`bronze_meta_sec.dataset_catalog`"
SYNC = "lake.`bronze_meta.dataset_sync`"
SYNC_SEC = "lake.`bronze_meta_sec.dataset_sync`"

AUDIT = ("_ingested_at", "_source_url", "_batch_id", "_row_hash", "_tenant")


def ident(nama: str) -> str:
    if not IDENT.match(nama):
        raise ValueError(f"nama tabel/kolom tidak sah: {nama!r}")
    return nama


def katalog(k: Konteks) -> list[dict[str, Any]]:
    """Katalog SEMUA dataset (primer + sekunder) — `store.catalog`."""
    return k.q(
        f"""SELECT slug, title, description, tags, toString(views) AS views, updated_at, tier, table_name FROM {META}
     UNION ALL
     SELECT slug, title, description, tags, toString(views) AS views, updated_at, tier, table_name FROM {META_SEC}"""
    )


def total_sync(k: Konteks) -> list[dict[str, Any]]:
    """slug → total untuk semua dataset — `store.syncTotals`."""
    return k.q(
        f"""SELECT slug, toString(total) AS total FROM {SYNC}
     UNION ALL SELECT slug, toString(total) AS total FROM {SYNC_SEC}"""
    )


def daftar_tabel(k: Konteks, database: str) -> set[str]:
    """`SHOW TABLES FROM silver|serving` (bukan `system.tables`: ditolak profil app_readonly)."""
    assert database in ("silver", "silver_sdi", "serving")
    return {r["name"] for r in k.q(f"SHOW TABLES FROM {database}")}


def baris_mart(
    tabel: str,
    kolom: tuple[tuple[str, str], ...],
    saring: str = "",
    urut: tuple[str, ...] = ("urut",),
) -> str:
    """SELECT baris mart Gold dalam bentuk kolom lama (`shared/gold.MART`).

    `tabel`, nama kolom, dan `urut` berasal dari konstanta kode (bukan input
    pengguna) dan tetap divalidasi `ident`. `saring` juga konstanta kode.
    """
    pilih = ", ".join(f"{ident(asal)}" if asal == nama else f"{ident(asal)} AS {ident(nama)}" for asal, nama in kolom)
    where = f" WHERE {saring}" if saring else ""
    kunci = ", ".join(ident(u) for u in urut)
    return f"SELECT {pilih} FROM gold.{ident(tabel)}{where} ORDER BY {kunci}"


def detail_mart(tabel: str, saring: str = "", urut: tuple[str, ...] = ("urut",)) -> str:
    """SELECT kolom `detail` (JSON baris sumber) dari mart gabungan."""
    where = f" WHERE {saring}" if saring else ""
    kunci = ", ".join(ident(u) for u in urut)
    return f"SELECT detail FROM gold.{ident(tabel)}{where} ORDER BY {kunci}"


def jumlah_mart(tabel: str, saring: str = "") -> str:
    """`count()` sebuah mart Gold."""
    where = f" WHERE {saring}" if saring else ""
    return f"SELECT toString(count()) AS c FROM gold.{ident(tabel)}{where}"


def buang_audit(r: dict[str, Any]) -> dict[str, Any]:
    return {c: v for c, v in r.items() if c not in AUDIT}


MART_READINESS = "gold.mart_gci_gpci_readiness"


def readiness_mart(k: Konteks, cakupan: str) -> list[dict[str, Any]]:
    """Baris `gold.mart_gci_gpci_readiness` satu cakupan (indikator/benchmark/kearney).

    Fase 2.1.7: kesiapan 28 indikator dibekukan pipeline; app hanya membaca hasil.
    """
    return k.q(
        """SELECT cakupan, urut, kode, payload, framework, dimensi, grup, nama, definisi,
                  pemilik, data_tersedia, draft_readiness, match, measure, catatan, status,
                  dataset, terbaru, tren, official_no
           FROM gold.mart_gci_gpci_readiness
           WHERE cakupan = {cakupan:String}
           ORDER BY urut""",
        {"cakupan": cakupan},
    )


def ping(k: Konteks) -> None:
    """Cek koneksi untuk `/v1/health` (bukan `system.*`)."""
    k.q("SELECT 1 AS ok")


COL = "lake.`bronze_meta.dataset_column`"
COL_SEC = "lake.`bronze_meta_sec.dataset_column`"


def kolom_dataset(k: Konteks, slug: str) -> list[dict[str, Any]]:
    """`store.columns`: definisi kolom satu dataset (primer lalu sekunder).

    Keanehan ditiru: `ORDER BY ord` hanya mengikat SELECT kedua dan mengurutkan `ord` sebagai teks.
    """
    return k.q(
        f"""SELECT key_asli, deskripsi, tipe, toString(ord) AS ord FROM {COL} WHERE slug={{slug:String}}
     UNION ALL
     SELECT key_asli, deskripsi, tipe, toString(ord) AS ord FROM {COL_SEC} WHERE slug={{slug:String}}
     ORDER BY ord""",
        {"slug": slug},
    )


def kunci_kolom(k: Konteks, slugs: list[str]) -> list[dict[str, Any]]:
    """`store.columnKeys`: pasangan slug–kolom untuk beberapa dataset."""
    return k.q(
        f"""SELECT slug, key_asli FROM {COL} WHERE slug IN {{slugs:Array(String)}}
     UNION ALL SELECT slug, key_asli FROM {COL_SEC} WHERE slug IN {{slugs:Array(String)}}""",
        {"slugs": slugs},
    )


def tier_dataset(k: Konteks, slugs: list[str]) -> list[dict[str, Any]]:
    """`store.tiers`: tier (primer/sekunder) beberapa dataset."""
    return k.q(
        f"""SELECT slug, tier FROM {META} WHERE slug IN {{slugs:Array(String)}}
     UNION ALL SELECT slug, tier FROM {META_SEC} WHERE slug IN {{slugs:Array(String)}}""",
        {"slugs": slugs},
    )


def tabel_untuk(k: Konteks, slug: str) -> str | None:
    """`table_name` (nama tabel Silver/Bronze) sebuah slug."""
    rows = k.q(
        f"""SELECT table_name FROM {META} WHERE slug={{slug:String}}
     UNION ALL SELECT table_name FROM {META_SEC} WHERE slug={{slug:String}} LIMIT 1""",
        {"slug": slug},
    )
    return rows[0]["table_name"] if rows else None


def baris_silver(k: Konteks, tabel: str) -> list[dict[str, Any]]:
    """`store.rowsForRaw`: seluruh baris Silver SDI tanpa audit & tanpa `id`.

    `silver_sdi` memuat kolom `id` (jejak baris sumber); konsumen internal
    (pemilihan indikator) tidak boleh melihatnya karena dulu kolom itu dibuang
    generator. Urutan simpan dipertahankan seperti Next.js.
    """
    return [{kk: v for kk, v in buang_audit(r).items() if kk != "id"} for r in k.q(
        f"SELECT * FROM silver_sdi.`{ident(tabel)}`"
    )]
