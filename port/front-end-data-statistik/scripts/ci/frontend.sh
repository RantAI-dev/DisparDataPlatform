#!/usr/bin/env bash
# Job `frontend` CI: eslint (pemisahan layer), typecheck, Vitest (unit/nuxt/nitro) dengan cakupan.
set -euo pipefail
cd "$(dirname "$0")/../.."
npm ci --no-audit --no-fund
npm run lint
npx nuxt typecheck
# Cakupan (plan 18): coverage/coverage-summary.json dibaca scripts/dokumen/bangun.py repo service.
npx vitest run --reporter=default --reporter=junit --outputFile.junit=test-results/vitest-junit.xml --coverage
