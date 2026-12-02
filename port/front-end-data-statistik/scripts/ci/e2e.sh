#!/usr/bin/env bash
# Job `e2e` CI: Nuxt hasil build + Playwright (tests/e2e) melawan Laravel + Data API palsu
# (fixture-server memutar fixtures/data-api). Laravel dan fixture-server ada di repo
# service-data-statistik: checkout-nya di SERVICE_REPO (bawaan: folder sebelah repo ini; di CI
# disiapkan job `ambil-service`). Laravel dijalankan LARAVEL_JALAN (bawaan:
# scripts/ci/laravel-e2e.sh repo service), dengan DB_* menunjuk Oracle. Port bisa diganti bila
# bentrok: E2E_FIXTURE_PORT (bawaan 18090) dan E2E_LARAVEL_PORT (bawaan 18000).
set -euo pipefail
AKAR="$(cd "$(dirname "$0")/../.." && pwd)"
SERVICE="$(cd "$AKAR" && cd "${SERVICE_REPO:-../service-data-statistik}" && pwd)"
cd "$AKAR"
FIXTURE_PORT="${E2E_FIXTURE_PORT:-18090}"
export LARAVEL_PORT="${E2E_LARAVEL_PORT:-18000}"
npm ci --no-audit --no-fund
[[ "${PLAYWRIGHT_SUDAH_ADA:-}" == "1" ]] || npx playwright install --with-deps chromium
npx nuxt build
export TOKEN_BERKAS="${TOKEN_BERKAS:-$AKAR/.e2e-token}" DATA_API_URL="http://127.0.0.1:$FIXTURE_PORT"
rm -f "$TOKEN_BERKAS" "$TOKEN_BERKAS.admin"
PORT="$FIXTURE_PORT" node "$SERVICE/tools/fixture-server/putar.mjs" &
(cd "$SERVICE" && ${LARAVEL_JALAN:-bash scripts/ci/laravel-e2e.sh}) &
trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
for _ in $(seq 1 120); do
  [[ -s "$TOKEN_BERKAS" ]] && curl -fsS --max-time 5 -o /dev/null http://127.0.0.1:$LARAVEL_PORT/api/v1/sistem/kesehatan && break
  sleep 5
done
NUXT_FRONTEND_TOKEN="$(cat "$TOKEN_BERKAS")" E2E_ADMIN_TOKEN="$(cat "$TOKEN_BERKAS.admin")"
export NUXT_FRONTEND_TOKEN E2E_ADMIN_TOKEN NUXT_LARAVEL_URL="http://127.0.0.1:$LARAVEL_PORT" E2E_LARAVEL_URL="http://127.0.0.1:$LARAVEL_PORT" \
  E2E_FIXTURE_URL="http://127.0.0.1:$FIXTURE_PORT"
CI=1 npx playwright test
