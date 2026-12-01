# CI di GitLab

Portal terdiri atas dua repo, masing-masing dengan `.gitlab-ci.yml` sendiri:

| Repo | Job |
|---|---|
| `service-data-statistik` (backend) | `image-php`, `paket`, `backend`, `dump-oracle`, `migrasi-xe21`, `fixture-server` |
| `front-end-data-statistik` (frontend) | `paket`, `ambil-service`, `frontend`, `e2e` |

Isi tiap job ada di `CONTRIBUTING.md`. Dokumen ini menjelaskan yang perlu disiapkan sekali di GitLab.

## Pengaturan sekali (Maintainer)

1. **Container Registry** aktif di kedua proyek (Settings → General → Visibility, project features).
   Job `image-php` mendorong image CI ke registry repo service.
2. **Allowlist job token** di repo service (Settings → CI/CD → Job token permissions): tambahkan
   proyek `front-end-data-statistik`. Tanpa ini job `ambil-service` (clone repo service) dan `e2e`
   (menarik image `php-ci:main`) di repo frontend gagal dengan 403/404.
3. **Pipeline pertama** repo service di branch default harus lulus lebih dulu: job `image-php`-nya
   membuat tag `php-ci:main` yang dipakai e2e repo frontend.

## Variabel CI

Pipeline **tidak membutuhkan secret**:

- `CI_REGISTRY*`, `CI_JOB_TOKEN`, dan `CI_SERVER_HOST` disediakan GitLab.
- `ORACLE_PASSWORD: portal_ci` di `.gitlab-ci.yml` hanya untuk Oracle XE sekali pakai di CI, bukan
  sandi server.
- Data API tidak dipanggil di CI (fixture), jadi token Data API **tidak** dimasukkan ke GitLab.

Repo frontend punya variabel `SERVICE_REF` (bawaan `main`): ref repo service yang dipakai e2e.
Ubah saat menguji pasangan branch yang mengubah kontrak backend–frontend.

Bila kelak image deploy di-push ke registry lain, tambahkan di Settings → CI/CD → Variables, dengan
**Masked** dan **Protected** dicentang (nilai diisi pemilik, tidak ditulis di repo):

| Variabel | Isi |
|---|---|
| `DEPLOY_REGISTRY` | alamat registry tujuan |
| `DEPLOY_REGISTRY_USER` | user registry |
| `DEPLOY_REGISTRY_PASSWORD` | sandi/token registry |

## Runner

- **Executor Docker**, `privileged = true` (job `image-php` dan `paket` memakai `docker:27-dind`),
  dan `volumes = ["/certs/client", "/cache"]` supaya TLS dind (`DOCKER_TLS_CERTDIR: /certs`) jalan.
- **Service Oracle XE**: `gvenzl/oracle-xe:18-slim-faststart` (job `backend`, `dump-oracle`, dan
  `e2e` repo frontend) dan `gvenzl/oracle-xe:21-slim-faststart` (`migrasi-xe21`). Varian
  `faststart` membawa database yang sudah diinisialisasi, jadi siap dalam hitungan detik.
  Masing-masing butuh ±2 GB RAM; image ±1,2–1,5 GB.
- **Runner dengan IPv6** (termasuk shared runner GitLab.com): setiap service Oracle memakai
  `entrypoint: *oracle-entrypoint` (`.oracle-entrypoint` di `.gitlab-ci.yml`). Tanpa itu database
  mendaftar ke listener lewat hostname container yang resolve ke IPv6, sedangkan listener hanya
  mendengar IPv4; database tidak pernah terdaftar dan job gagal menunggu Oracle dengan
  `ORA-12514: listener does not currently know of service`. Entrypoint itu menulis skrip
  `/container-entrypoint-startdb.d/listener-ipv4.sql` (`LOCAL_LISTENER` ke `127.0.0.1`) lalu
  menjalankan entrypoint asli image. Pertahankan saat mengganti image atau versi Oracle.
- **Memori**: job terberat `e2e` (Oracle + PHP + Node + Chromium) ±4–6 GB. Sarankan runner ≥ 8 GB
  RAM dengan `concurrent = 1` (atau ≥ 16 GB untuk 2), disk ≥ 40 GB untuk image dan cache.
- **Kuota menit**: job Oracle lama (beberapa menit hanya untuk start). Bila memakai shared runner
  GitLab.com, perhatikan kuota menit compute grup; runner sendiri tidak terkena kuota itu.
- **Egress runner**: Docker Hub (`docker`, `node`, `php`, `gvenzl/oracle-xe`), packagist dan
  getcomposer.org, registry npm, nodejs.org (`pasang-node.sh`), CDN Playwright (Chromium), dan
  download.oracle.com (Instant Client). Bila Docker Hub diblokir, ganti nama image ke mirror atau
  Dependency Proxy GitLab.

## Memeriksa konfigurasi

1. Pipeline editor GitLab (Build → Pipeline editor → Validate) lulus di kedua repo, atau lokal
   `gitlab-ci-local --list`.
2. `image-php` berhasil push ke registry repo service; `backend` dan `migrasi-xe21` menarik
   `$PHP_CI_IMAGE` dari sana.
3. Di repo frontend, `ambil-service` lulus (clone + salinan OpenAPI sama), lalu `e2e` menarik
   `php-ci:main`.
4. `paket` di kedua repo membangun image deploy tanpa push.
