"""Penjaga SQL buatan AI, port `platform-v2/lib/ai/sql-guard.ts`.

Ini lapis pertama saja. Lapis kedua adalah akun ClickHouse `dispar_app` (profil `app_readonly`:
readonly=1, 30 dtk, 100 ribu baris), yang juga menolak table function seperti url() di mode readonly.

Aturan: satu statement SELECT/WITH, hanya database `silver` dan `serving`, tanpa table function,
tanpa SETTINGS/FORMAT, dan hasil selalu dibungkus LIMIT. Pesan galat sama dengan v2 karena
diteruskan ke LLM sebagai hasil tool.

SENGAJA MENYIMPANG dari v2 (lebih ketat): v2 masih membersihkan teks dengan tiga regex berurutan
(komentar `--`, komentar blok, lalu string). Urutan itu bisa di-bypass: `--` atau `/*` di DALAM string
memakan kutip penutupnya, sehingga referensi `lake.`/`system.` sesudahnya ikut terhapus dari teks
yang diperiksa (`SELECT '--', * FROM lake.x`). Di sini teks dibaca sekali dari kiri ke kanan oleh
`_pindai`. Akibat tambahan: string, identifier, atau komentar yang tidak ditutup, komentar blok
bersarang, dan heredoc `$…$` ditolak.

Pengetatan lain yang tidak ada di v2: setiap referensi `db.nama` di posisi MANA PUN (bukan hanya
sesudah FROM/JOIN: comma join, `x IN db.t`, …) ditolak bila `db` adalah database ClickHouse selain
`silver`/`serving` (daftar dari `SHOW DATABASES`, diberikan pemanggil) atau ada di `TETAP_TERLARANG`;
fungsi yang membaca objek lewat nama string (dictGet*, dictHas, dictIsIn, joinGet*) juga ditolak.
`alias.kolom` tetap boleh selama alias bukan nama database.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass

_KATA_TULIS = re.compile(
    r"\b(insert|alter|drop|delete|update|create|truncate|attach|detach|rename|grant|revoke|optimize|kill|exchange"
    r"|undrop|backup|restore)\b",
    re.I,
)

_FUNGSI_TABEL = re.compile(
    r"\b(url|urlcluster|s3|s3cluster|gcs|azureblobstorage\w*|hdfs\w*|file|filecluster|remote|remotesecure|cluster"
    r"|clusterallreplicas|mysql|postgresql|sqlite|mongodb|redis|jdbc|odbc|executable|input|iceberg\w*|deltalake\w*"
    r"|hudi\w*|merge|loop|viewifpermitted|fuzzjson|generaterandom|ytsaurus|arrowflight"
    r"|numbers\w*|zeros\w*|primes|generate_series|mergetree\w*|dictionary)\s*\(",
    re.I,
)
# Fungsi apa pun tepat di posisi tabel (setelah FROM/JOIN) adalah table function: menyimpang dari v2,
# yang hanya punya daftar hitam. `ARRAY JOIN f(...)` bukan posisi tabel, jadi dikecualikan.
_FUNGSI_DI_POSISI_TABEL = re.compile(r"\b(?:from|join)\s+[a-z_][a-z0-9_]*\s*\(", re.I)
_ARRAY_JOIN = re.compile(r"\barray\s+join\b", re.I)

_TABEL_BERKUALIFIKASI = re.compile(r"\b(?:from|join)\s+[`\"]?([a-z_][a-z0-9_]*)[`\"]?\s*\.\s*[`\"]?[a-z0-9_]", re.I)
_DB_TERLARANG = re.compile(r"\b(system|information_schema|lake)\s*\.\s*[`\"a-z_]", re.I)

# Tetap ditolak walau `SHOW DATABASES` tidak memuatnya (dibandingkan tanpa beda huruf besar/kecil).
TETAP_TERLARANG = frozenset({"system", "information_schema", "lake", "default"})
_DIIZINKAN = ("silver", "serving")
# `nama.nama` di mana pun; bagian tengah `a.b.c` tidak dihitung (didahului titik).
_REFERENSI = re.compile(r"(?<![\w.])([A-Za-z_][A-Za-z0-9_]*)\s*\.\s*[A-Za-z0-9_]")
_FUNGSI_BACA_NAMA = re.compile(r"\b(dictget\w*|dicthas|dictisin|joinget\w*)\s*\(", re.I)


@dataclass(frozen=True)
class HasilJaga:
    ok: bool
    sql: str = ""
    error: str = ""


class _SqlTakSah(ValueError):
    pass


def _tutup(sql: str, i: int, kutip: str) -> tuple[str, int]:
    """Isi literal/identifier ber-kutip mulai `i` (sesudah kutip pembuka) → (isi, indeks sesudah penutup)."""
    isi: list[str] = []
    while i < len(sql):
        c = sql[i]
        if c == "\\" and i + 1 < len(sql):
            isi.append(sql[i + 1])
            i += 2
        elif c == kutip and sql[i + 1 : i + 2] == kutip:
            isi.append(kutip)
            i += 2
        elif c == kutip:
            return "".join(isi), i + 1
        else:
            isi.append(c)
            i += 1
    raise _SqlTakSah("SQL tidak lengkap: string, identifier, atau komentar tidak ditutup")


def _pindai(sql: str) -> str:
    """Teks yang dibaca ClickHouse di luar string dan komentar, dibaca sekali dari kiri ke kanan.

    String literal → `''`; identifier `"…"`/`` `…` `` → nama polos diapit spasi (supaya cek kata kunci
    dan db bekerja pada nama sebenarnya); komentar (`--`, `#`, `/* */`) → spasi.
    """
    keluar: list[str] = []
    i = 0
    while i < len(sql):
        c, dua = sql[i], sql[i : i + 2]
        if c == "'":
            _, i = _tutup(sql, i + 1, "'")
            keluar.append("''")
        elif c in '"`':
            nama, i = _tutup(sql, i + 1, c)
            keluar.append(f" {nama} ")
        elif dua == "--" or c == "#":
            akhir = sql.find("\n", i)
            i = len(sql) if akhir < 0 else akhir
            keluar.append(" ")
        elif dua == "/*":
            akhir = sql.find("*/", i + 2)
            if akhir < 0:
                raise _SqlTakSah("SQL tidak lengkap: string, identifier, atau komentar tidak ditutup")
            # ClickHouse dan pemindai bisa berbeda soal komentar bersarang; tolak saja.
            if "/*" in sql[i + 2 : akhir]:
                raise _SqlTakSah("Komentar blok bersarang tidak diizinkan")
            i = akhir + 2
            keluar.append(" ")
        elif c == "$":
            raise _SqlTakSah("Heredoc ($…$) tidak diizinkan")
        else:
            keluar.append(c)
            i += 1
    return "".join(keluar)


def jaga_sql(mentah: str | None, limit: int = 500, database_lain: Collection[str] = ()) -> HasilJaga:
    """`database_lain`: nama database ClickHouse yang ada (hasil `SHOW DATABASES`); selain silver/serving ditolak."""
    sql = re.sub(r";+\s*$", "", str(mentah if mentah is not None else "").strip())
    if not sql:
        return HasilJaga(False, error="SQL kosong")
    try:
        polos = _pindai(sql)
    except _SqlTakSah as e:
        return HasilJaga(False, error=str(e))
    if ";" in polos:
        return HasilJaga(False, error="Hanya satu statement yang diizinkan")
    if not re.match(r"^\s*\(?\s*(with|select)\b", polos, re.I):
        return HasilJaga(False, error="Hanya SELECT/WITH yang diizinkan")
    if _KATA_TULIS.search(polos):
        return HasilJaga(False, error="Query mengandung perintah tulis — ditolak")
    if re.search(r"\bsettings\b", polos, re.I):
        return HasilJaga(False, error="SETTINGS tidak diizinkan")
    if re.search(r"\bformat\s+[a-z]", polos, re.I):
        return HasilJaga(False, error="FORMAT tidak diizinkan")
    if _FUNGSI_TABEL.search(polos) or _FUNGSI_DI_POSISI_TABEL.search(_ARRAY_JOIN.sub("array_join", polos)):
        return HasilJaga(False, error="Table function (url/s3/remote/file/…) tidak diizinkan")
    if _FUNGSI_BACA_NAMA.search(polos):
        return HasilJaga(False, error="Fungsi pembaca objek lewat nama (dictGet/dictHas/joinGet/…) tidak diizinkan")
    # Setiap nama tabel berkualifikasi db.tabel harus di silver atau serving.
    for m in _TABEL_BERKUALIFIKASI.finditer(polos):
        db = m[1].lower()
        if db not in ("silver", "serving"):
            return HasilJaga(False, error=f"Database '{db}' tidak diizinkan — hanya silver.* dan serving.*")
    if _DB_TERLARANG.search(polos):
        return HasilJaga(False, error="Hanya silver.* dan serving.* yang boleh dibaca")
    for m in _REFERENSI.finditer(polos):
        db = m[1]
        if db not in _DIIZINKAN and (db in database_lain or db.lower() in TETAP_TERLARANG):
            return HasilJaga(False, error=f"Database '{db}' tidak diizinkan — hanya silver.* dan serving.*")
    batas = max(1, min(limit, 5000))
    return HasilJaga(True, sql=f"SELECT * FROM (\n{sql}\n) LIMIT {batas}")
