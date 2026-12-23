#!/usr/bin/env bash
# Pass a Linux release binary matching the Docker engine architecture.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -B tests/verification_audit.py
binary=${1:-./bless}
[[ -x "$binary" ]] || { echo 'Build the Linux release executable first.' >&2; exit 1; }
binary=$(cd "$(dirname "$binary")" && pwd -P)/$(basename "$binary")
fixtures=$(mktemp -d)
trap 'rm -rf "$fixtures"' EXIT
image=$(docker build --quiet - < verification/Dockerfile)
args=(--rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges
      --tmpfs /tmp:rw,nosuid,nodev,noexec,size=32m --pids-limit 64
      -v "$PWD/verification:/verify:ro")
# Only the generator gets a writable fixture directory; no pager is mounted.
docker run "${args[@]}" --user "$(id -u):$(id -g)" -v "$fixtures:/fixtures:rw" "$image" --prepare
chmod 755 "$fixtures"
docker run "${args[@]}" --user 65534:65534 --memory=256m --memory-swap=256m \
  -v "$fixtures:/fixtures:ro" -v "$binary:/bless:ro" "$image"
