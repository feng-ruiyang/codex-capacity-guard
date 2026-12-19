# Quota Steer

Send a one-time wrap-up request to a local Codex task when the **remaining** weekly or five-hour quota reaches your chosen percentage. Each conversation has its own setting. No API key or polling daemon is required.

[中文](README.md) · [Latest release](https://github.com/feng-ruiyang/codex-capacity-guard/releases/latest) · [Signing and builds](packaging/README.md)

## Ubuntu 22.04+ and Debian 12+

Install the project-specific APT source once. It embeds the archive key and scopes trust to this repository. You will also need a local Codex CLI with plugin and hook support.

~~~bash
curl -fsSL https://raw.githubusercontent.com/feng-ruiyang/codex-capacity-guard/apt/quota-steer.sources -o quota-steer.sources &&
echo '2a992302f0111b9fad7bf41ff6fa86cddf4d3dafeb41e73f9cc4d09b584c18c9  quota-steer.sources' | sha256sum -c - &&
sudo install -m 0644 quota-steer.sources /etc/apt/sources.list.d/quota-steer.sources &&
sudo apt update &&
sudo apt install quota-steer
quota-steer setup
~~~

Run setup as the user who runs Codex. To skip adding a source, download the .deb from Releases and verify it against SHA256SUMS. Run `sudo apt install ./quota-steer_1.2.1_all.deb` followed by `quota-steer setup`.

## macOS and other Linux systems

Extract the portable release zip in a permanent directory and run `bash install.sh` inside the extracted folder. You need Python 3.9+ and a local Codex installation. Include `~/.local/bin` in your PATH.

## First use

Open `codex`, enter `/hooks` and review the three plugin hooks. Trust them only after reviewing [the script](quota-steer/plugin/hooks/guard.py). Run the commands below in a regular terminal. The CLI currently prints messages in Chinese.

~~~bash
quota-steer doctor
quota-steer list
quota-steer set 40 --latest -m 'Save your progress, list open items and wrap up.'
quota-steer test --latest
quota-steer status --latest
quota-steer off --latest
~~~

Use `-t THREAD_ID` instead of `--latest` for concurrent conversations. The default window is weekly. Use `--window 5h` for the five-hour window or `--window any` for the lower of the available readings. Set a persistent default with `quota-steer message --global 'Please wrap up.'`.

The plugin checks recent local quota records on prompt submission and supported tool boundaries. It attempts native steering on a matching local app server and falls back to hook context. Long commands and delayed readings can result in overshoot. This is an advisory reminder. It never starts another turn or forces tasks to stop.

Run `quota-steer setup` after package upgrades and review changed hooks. To uninstall, run `quota-steer setup --remove` before `sudo apt remove quota-steer`. For portable installs use `bash install.sh --remove`.

Based on [Capacity Guard](https://github.com/brumelight/codex-capacity-guard) by BrumeLight, distributed under the [MIT license](LICENSE).
