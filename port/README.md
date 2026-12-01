# Portal Disparekraf (Nuxt + Laravel)

Kode portal baru untuk server Kominfo (batch `plans/2026-10-21-portal-*`, plan 10–19). Klien
menyediakan dua repo GitLab, jadi kode dibagi ke dua folder yang isinya sama persis dengan repo itu:

| Folder | Repo GitLab | Isi |
|---|---|---|
| `service-data-statistik/` | `kskpsi/service-data-statistik` | backend Laravel, fixture Data API, dokumen serah terima, paket deploy kedua repo |
| `front-end-data-statistik/` | `kskpsi/front-end-data-statistik` | frontend Nuxt |

Perkakas lintas repo (dev lokal, e2e, dokumen) mengandaikan kedua folder bersebelahan, seperti di
sini. Mulai dari `service-data-statistik/README.md`. Pembagian dan alasannya:
`service-data-statistik/docs/adr/0001-arsitektur.md` bagian *Pemisahan repo*.
