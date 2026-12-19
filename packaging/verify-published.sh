#!/usr/bin/env bash
# Integration test for disposable, clean Ubuntu GitHub-hosted runners only.
set -euo pipefail
[[ "$GITHUB_ACTIONS" == true && "$RUNNER_ENVIRONMENT" == github-hosted ]]
cd "$(dirname "$0")/.."
version=$(cat quota-steer/VERSION)
base=https://raw.githubusercontent.com/feng-ruiyang/codex-capacity-guard/apt
curl --retry 4 --fail --silent --show-error --location "$base/quota-steer.sources" -o "$RUNNER_TEMP/quota-steer.sources"
cmp packaging/quota-steer.sources "$RUNNER_TEMP/quota-steer.sources"
source_file=/etc/apt/sources.list.d/quota-steer.sources
sudo install -m 0644 "$RUNNER_TEMP/quota-steer.sources" "$source_file"
sudo apt -o "Dir::Etc::sourcelist=$source_file" -o "Dir::Etc::sourceparts=-" -o APT::Update::Error-Mode=any update
apt-cache policy quota-steer
sudo apt install -y quota-steer
test "$(dpkg-query -W -f='${Version}' quota-steer)" = "$version"
quota-steer --version
quota-steer test --global
test -z "$(dpkg -V quota-steer)"
cmp quota-steer/plugin/hooks/guard.py /usr/share/quota-steer/plugin/hooks/guard.py
sudo apt remove -y quota-steer
test ! -e /usr/bin/quota-steer
