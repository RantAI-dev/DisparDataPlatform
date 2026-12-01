#!/bin/sh
# Job `paket` CI: bangun image deploy frontend (Dockerfile) tanpa push, supaya paket deploy tidak
# rusak diam-diam. POSIX sh: image docker:27 di GitLab tidak membawa bash.
set -eu
cd "$(dirname "$0")/../.."
docker build -t "dispar-portal-frontend:${PAKET_TAG:-ci}" .
