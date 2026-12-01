#!/bin/sh
# Job `paket` CI: bangun image deploy backend (deploy/backend.Dockerfile) tanpa push, supaya paket
# deploy tidak rusak diam-diam. POSIX sh: image docker:27 di GitLab tidak membawa bash. Image
# frontend dibangun di repo front-end-data-statistik.
set -eu
cd "$(dirname "$0")/../.."
TAG="${PAKET_TAG:-ci}"
docker build -f deploy/backend.Dockerfile -t "dispar-portal-backend:$TAG" .
# Image backend harus membawa oci8 dan konfigurasi nginx yang valid.
docker run --rm --entrypoint sh "dispar-portal-backend:$TAG" -c 'php -m | grep -qx oci8 && nginx -t -q'
