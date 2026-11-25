# RBAC `dispar_app` — berkas siap pakai, BELUM diterapkan

Folder ini berisi langkah Fase 3.4 Medallion: membatasi akun aplikasi
(`dispar_app`, dipakai `dispar-v2` dan `dispar-data-api`) menjadi **hanya
`SELECT`** pada objek yang benar-benar dibaca kode baru.

| Berkas | Fungsi | Dijalankan? |
|---|---|---|
| `01-grant-dispar-app.sql` | cabut grant lebar `ON *.*`, beri grant sempit | **belum** |
| `02-uji-negatif.sh` | asersi `ACCESS_DENIED` untuk Bronze/`silver`/`_staging`/`system` | **belum** |
| `03-rollback-rbac.sql` | kembalikan grant lebar 2026-11-25 | **belum** |
| `04-bersih-bersih-schema-lama.sql` | drop `serving.*`, `konform.*`, `silver.dim_*_lama`, view `silver.*` lama | **belum** |

Urutan pemakaian ada di [`../../docs/medallion-DEPLOY.md`](../../docs/medallion-DEPLOY.md)
langkah 6 dan 8. Jangan menjalankan satu pun berkas di sini sebelum gerbang di
runbook terpenuhi.

## Kenapa `users-dispar.xml` tidak diubah

`lakehouse/clickhouse/users-dispar.xml` mendefinisikan user saat container
ClickHouse start. Menambahkan `<grants>` di sana berarti penguncian **otomatis
aktif pada restart/redeploy berikutnya** — bertentangan dengan syarat "siapkan,
jangan terapkan" (RBAC baru boleh aktif setelah 48 jam stabil).

Karena itu grant ditulis sebagai SQL yang dijalankan manual pada langkah 6.
Bila nanti ingin deklaratif (tahan recreate container), pindahkan isi
`01-grant-dispar-app.sql` ke blok berikut di XML **pada saat** langkah 6
dijalankan:

```xml
<dispar_app>
    <password from_env="CH_APP_PASSWORD"/>
    <networks><ip>::/0</ip></networks>
    <profile>app_readonly</profile>
    <quota>default</quota>
    <grants>
        <query>GRANT SELECT ON gold.*</query>
        <query>GRANT SELECT ON silver_sdi.*</query>
        <!-- … daftar lengkap dari 01-grant-dispar-app.sql … -->
    </grants>
</dispar_app>
```

Perhatikan: grant lebar yang ada sekarang berasal dari `default` ClickHouse untuk
user XML, jadi blok `<grants>` perlu disertai `REVOKE ALL ON *.*` (tidak bisa
ditulis di XML) atau dijalankan sekali lewat SQL setelah container start.
