#!/usr/bin/env bash
# Install only on ephemeral Actions runners. Verify before executing the compiler.
set -euo pipefail
case "$1" in
  linux-x86_64) digest=0c5e90877eda2a174500dbe02f37b35b0c5e771a7e60919b3eb42cb517fd7e84 ;;
  macos-arm64) digest=d480f13c805a11a829297fd5dcc9cb0cef71fbcbbacae87725dd3edaabdbe566 ;;
  *) exit 2 ;;
esac
# Other CI providers pass a private temporary directory and set PATH themselves.
cd "${2:-$RUNNER_TEMP}"
curl -fLsS --retry 3 "https://github.com/anomalyco/blood/releases/download/v0.0.25/blood-0.0.25-$1.tar.gz" -o blood.tar.gz
echo "$digest  blood.tar.gz" | shasum -a 256 -c -
mkdir toolchain
tar -xzf blood.tar.gz -C toolchain
chmod +x toolchain/blood
if [[ $# -eq 1 ]]; then
  echo "$RUNNER_TEMP/toolchain" >> "$GITHUB_PATH"
fi
