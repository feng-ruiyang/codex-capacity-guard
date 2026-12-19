#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
apt_dir="$(cd "$1" && pwd)"
assets="$(cd "$2" && pwd)"
temp="$(mktemp -d)"
export GNUPGHOME="$temp"
gpg --batch --dearmor -o "$temp/public.gpg" "$apt_dir/quota-steer.asc"
fingerprint="$(gpg --show-keys --with-colons "$temp/public.gpg" | awk -F: '/^fpr:/{print $10; exit}')"
test "$fingerprint" = 19F396E946B244D0E44B3C8ED8920E648EC0797A
gpgv --keyring "$temp/public.gpg" --output "$temp/metadata" "$apt_dir/InRelease"
cmp "$temp/metadata" "$apt_dir/Release"
gpgv --keyring "$temp/public.gpg" "$apt_dir/Release.gpg" "$apt_dir/Release"
gpgv --keyring "$temp/public.gpg" "$assets/SHA256SUMS.asc" "$assets/SHA256SUMS"
(cd "$assets" && shasum -a 256 -c SHA256SUMS)
(cd "$apt_dir" && awk '/^ [0-9a-f]+ /{print $1"  "$3}' Release | shasum -a 256 -c -)
cmp "$assets/quota-steer.sources" "$apt_dir/quota-steer.sources"
cmp "$apt_dir/pool/quota-steer_$(cat quota-steer/VERSION)_all.deb" "$assets/quota-steer_$(cat quota-steer/VERSION)_all.deb"
python3 -IB packaging/build.py "$temp/rebuilt"
cmp "$temp/rebuilt/quota-steer_$(cat quota-steer/VERSION)_all.deb" "$assets/quota-steer_$(cat quota-steer/VERSION)_all.deb"
