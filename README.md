# Quota Steer · 额度收尾

[![Ubuntu package test](https://github.com/feng-ruiyang/codex-capacity-guard/actions/workflows/ubuntu.yml/badge.svg?branch=quota-steer)](https://github.com/feng-ruiyang/codex-capacity-guard/actions/workflows/ubuntu.yml)
[![Release](https://img.shields.io/github/v/release/feng-ruiyang/codex-capacity-guard?label=release)](https://github.com/feng-ruiyang/codex-capacity-guard/releases/latest)
[![MIT](https://img.shields.io/badge/license-MIT-2563eb)](LICENSE)

**在 Codex 额度耗尽前，给当前任务发一句收尾提醒。** 按对话设置剩余百分比，支持周额度、5 小时额度和自定义 Steer 文案。只在本机运行，无需单独的 API 密钥。

[English](README.en.md) · [命令手册](quota-steer/README.md) · [下载](https://github.com/feng-ruiyang/codex-capacity-guard/releases/latest) · [签名和构建](packaging/README.md)

~~~console
$ quota-steer set 40 --latest -m '请保存进度，列出尚未验证的部分，然后结束。'
$ quota-steer test --latest
Steer（会话） 请保存进度，列出尚未验证的部分，然后结束。
模拟剩余 45%  未触发
模拟剩余 40%  触发一次
模拟剩余 39%  未触发
本地模拟通过，未向真实会话发送消息。
~~~

## 安装

需要支持插件和 Hooks 的本机 Codex CLI。ChatGPT 桌面版中的本地 Codex 任务也可以使用。普通网页聊天、手机和云端任务不在监控范围内。

### Ubuntu 22.04+ 和 Debian 12+

首次使用时添加项目的独立 APT 源。下面的命令会校验源文件，内嵌公钥只用于这个源。

~~~bash
curl -fsSL https://raw.githubusercontent.com/feng-ruiyang/codex-capacity-guard/apt/quota-steer.sources -o quota-steer.sources &&
echo '2a992302f0111b9fad7bf41ff6fa86cddf4d3dafeb41e73f9cc4d09b584c18c9  quota-steer.sources' | sha256sum -c - &&
sudo install -m 0644 quota-steer.sources /etc/apt/sources.list.d/quota-steer.sources &&
sudo apt update &&
sudo apt install quota-steer
~~~

接着用日常运行 Codex 的普通用户注册插件。

~~~bash
quota-steer setup
~~~

只想安装当前版本？下载 [quota-steer_1.2.1_all.deb](https://github.com/feng-ruiyang/codex-capacity-guard/releases/download/v1.2.1/quota-steer_1.2.1_all.deb) 并核对 [SHA256SUMS](https://github.com/feng-ruiyang/codex-capacity-guard/releases/download/v1.2.1/SHA256SUMS)，在下载目录运行 `sudo apt install ./quota-steer_1.2.1_all.deb`，再执行 `quota-steer setup`。

### macOS 和其他 Linux 发行版

需要 Python 3.9+。下载 [便携安装包](https://github.com/feng-ruiyang/codex-capacity-guard/releases/download/v1.2.1/quota-steer-1.2.1.zip) 后解压到长期保留的位置，进入 `quota-steer` 目录运行 `bash install.sh`。也可以从源码安装。

~~~bash
git clone --branch v1.2.1 --depth 1 https://github.com/feng-ruiyang/codex-capacity-guard.git
cd codex-capacity-guard
bash install.sh
~~~

### 首次启用

1. 运行 `codex`，在交互终端输入 `/hooks`，检查并信任 Quota Steer 的三项钩子。它们均调用 [guard.py](quota-steer/plugin/hooks/guard.py)。
2. 在普通终端运行 `quota-steer doctor`，确认三项均为 `trusted`。
3. 在新对话开始工作。插件默认关闭，每次设置只提醒一次。

## 选择对话和文案

~~~bash
quota-steer list                              # 找到会话 ID 和工作目录
quota-steer set 40 --latest                   # 最近活动的主对话，周额度下限 40%
quota-steer set 15 --latest --window 5h       # 改为 5 小时额度下限 15%
quota-steer message --global '额度将尽，请保存进度后结束。'
quota-steer message --latest '请总结测试结果，停止新增任务。'
quota-steer status --latest
quota-steer off --latest
~~~

多个对话同时运行时，把 `--latest` 换成 `-t 会话ID`，避免选到其他对话。也可以直接在目标对话单独发送 `额度下限 40`、`额度状态` 或 `关闭额度提醒`。

## 触发时机

钩子在提交消息和受支持的工具调用前后读取当前对话的本地额度记录。到线后，优先用 `turn/steer` 向当前轮次追加消息，无法确认时使用 Hook 的 `additionalContext`。两条路径都不另起任务。读数缺失或过期时继续等待。

**这是提醒，不能保证精确停在 40%。** 纯推理、正在运行的长命令、记录写入延迟和其他会话的消耗都可能影响实际余量。插件不会强制中断工作、访问登录文件或购买额度。

## 维护

- [完整用法、升级与卸载](quota-steer/README.md)
- [工作流与安装测试](.github/workflows/ubuntu.yml)
- [构建、签名和发布](packaging/README.md)

本项目基于 [BrumeLight 的 Capacity Guard](https://github.com/brumelight/codex-capacity-guard) 开发。[上游快照](upstream/) 保留供参考。遵循 [MIT 许可](LICENSE)。
