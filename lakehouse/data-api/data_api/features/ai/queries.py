"""SQL peta data AI, disalin dari `platform-v2/lib/ai/data-map.ts`.

Hanya SHOW TABLES / DESCRIBE / SELECT: akun `dispar_app` tidak bisa membaca `system.*`
(QUERY_CACHE_USED_WITH_SYSTEM_TABLE). Nama tabel dan kolom berasal dari SHOW TABLES/DESCRIBE,
bukan dari pengguna. SQL buatan LLM tidak ada di sini: ia lewat `penjaga_sql.jaga_sql` di `agen.py`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from data_api.shared.konteks import Konteks

NS_KATALOG = ("bronze_meta", "bronze_meta_sec")


def ident(nama: str) -> str:
    return "`" + nama.replace("`", "\\`") + "`"


def daftar_tabel(k: Konteks, db: str) -> list[str]:
    """Urutan SHOW TABLES dipertahankan: daftar di prompt mengikutinya."""
    assert db in ("silver", "serving")
    return [r["name"] for r in k.q(f"SHOW TABLES FROM {db}")]


def daftar_database(k: Konteks) -> list[str]:
    """Untuk penjaga SQL: setiap database selain silver/serving ditolak di SQL buatan LLM."""
    return [r["name"] for r in k.q("SHOW DATABASES")]


def katalog(k: Konteks, ns: str) -> list[dict[str, Any]]:
    assert ns in NS_KATALOG
    return k.q(
        f"""SELECT ifNull(table_name,'') table_name, ifNull(title,'') title,
                ifNull(description,'') description, ifNull(tier,'') tier
         FROM lake.`{ns}.dataset_catalog`"""
    )


def kolom(k: Konteks, db: str, nama: str) -> list[dict[str, Any]]:
    return k.q(f"DESCRIBE TABLE {db}.{ident(nama)}")


def statistik(k: Konteks, db: str, nama: str, kolom_: list[tuple[str, str]], sampel_n: int) -> dict[str, Any]:
    """Satu baris: `__n`, lalu `mn{i}`/`mx{i}` (angka/tanggal) atau `u{i}`/`s{i}` (teks) per kolom."""
    ekspresi = ["count() AS __n"]
    for i, (nama_kolom, jenis) in enumerate(kolom_):
        c = ident(nama_kolom)
        if jenis in ("num", "date"):
            ekspresi += [f"toString(min({c})) AS mn{i}", f"toString(max({c})) AS mx{i}"]
        elif jenis == "text":
            ekspresi += [
                f"uniq({c}) AS u{i}",
                f"arrayMap(x -> substring(x, 1, 48), arraySort(groupUniqArray({sampel_n})({c}))) AS s{i}",
            ]
    hasil = k.q(f"SELECT {', '.join(ekspresi)} FROM {db}.{ident(nama)}")
    return hasil[0] if hasil else {}
