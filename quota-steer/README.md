# 额度收尾 · Quota Steer

给 **ChatGPT 桌面版中的本机 Codex 任务** 或 Codex CLI 设置剩余额度下限。每个对话独立，默认关闭。假设周额度还剩 45%，在终端运行 `quota-steer set 40`，再正常发任务。读数降至 40% 或更低时，插件给这一轮的模型追加一次原话。

> 模型额度达到下限，请尽快结束工作

这是收尾提醒。模型仍可能执行收尾操作，实际剩余量可能低于目标值。如果必须留出 40%，可以按任务实际消耗把提醒提前几个百分点。

## Debian 和 Ubuntu

Ubuntu 22.04+、Debian 12+ 可使用这个独立的 APT 源。首次添加时校验源文件，内嵌的公钥只用于此源。需要 Python 3.9+、支持插件的 Codex CLI，以及可以访问 GitHub 的网络。

~~~sh
curl -fsSL https://raw.githubusercontent.com/feng-ruiyang/codex-capacity-guard/apt/quota-steer.sources -o quota-steer.sources &&
echo '2a992302f0111b9fad7bf41ff6fa86cddf4d3dafeb41e73f9cc4d09b584c18c9  quota-steer.sources' | sha256sum -c - &&
sudo install -m 0644 quota-steer.sources /etc/apt/sources.list.d/quota-steer.sources &&
sudo apt update &&
sudo apt install quota-steer
~~~

用你日常运行 Codex 的账号执行 `quota-steer setup`。进入 `codex`，在 `/hooks` 检查并信任插件的三项钩子，退出后用 `quota-steer doctor` 确认。升级时运行 `sudo apt update && sudo apt install --only-upgrade quota-steer`，然后重新运行 `quota-steer setup` 刷新插件缓存。插件脚本有变动时需要重新信任。

如果只想安装一次，可以从 [GitHub Releases](https://github.com/feng-ruiyang/codex-capacity-guard/releases/latest) 下载适用于所有架构的 .deb 和 SHA256SUMS。核对校验值后在下载目录执行 `sudo apt install ./quota-steer_1.2.1_all.deb`，然后同样运行 `quota-steer setup`。此方式不会配置自动更新源。

卸载时先运行 `quota-steer setup --remove`，再执行 `sudo apt remove quota-steer`。如果添加过源，可执行 `sudo rm /etc/apt/sources.list.d/quota-steer.sources && sudo apt update`。自定义文案和会话状态可能保留在各自用户的插件数据目录中。

## macOS 和源码安装

macOS 和 Linux，Python 3.9+，需要支持插件 Hooks 的本机 Codex。已在 macOS、Python 3.9 和 Codex CLI 0.178.0-alpha.5 上测试。不需要 API 密钥。网页聊天、手机和云端任务无法运行这份本机插件。

安装时在本目录运行 `bash install.sh`。GitHub 用户请进入分支的 `quota-steer/` 子目录，上游项目保留在 upstream/ 目录供参考。安装器把 `quota-steer` 链接到 `~/.local/bin`，请保留整个安装目录。若命令不在 PATH，执行 `export PATH="$HOME/.local/bin:$PATH"`。

首次运行 `codex`，在交互终端输入 `/hooks`。检查并信任 `quota-steer` 的 `UserPromptSubmit`、`PreToolUse`、`PostToolUse` 三项，均应调用本插件的 `python3 -I -B "…/hooks/guard.py"`。若 macOS 只装了 ChatGPT 桌面版，可在终端运行 `/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex` 进入 CLI。安装器不会替你授予信任。信任后用新对话验证。

## 终端使用

~~~sh
quota-steer doctor           # 检查钩子，全部就绪时退出码为 0
quota-steer list             # 最近 10 个本机会话，显示时间、ID 和工作目录
quota-steer set 40           # 周额度还剩 40% 时提醒
quota-steer status           # 查看当前余量、下限和触发状态
quota-steer off              # 取消
~~~

默认使用环境变量 `CODEX_THREAD_ID` 指向的会话。普通终端没有这个变量时，仅在当前目录匹配到唯一主会话时自动选择。若有多个对话，用 `-t` 指定完整 ID 或唯一前缀，或者显式用 `--latest` 选择最近更新的主会话。比如下面的前缀要替换成 `list` 显示的实际值。

~~~sh
quota-steer set 40 -t 01234567
quota-steer status -t 01234567
quota-steer off -t 01234567
quota-steer set 20 --latest --window 5h
quota-steer set 15 --latest --window any
~~~

`--window` 可选 `weekly`（默认）、`5h` 和 `any`（两个窗口中较低的有效余量）。命令直接读写本地设置，不向模型发送配置消息。已经加载并信任钩子的运行中对话会在下一次有效检查时看到修改。按最近活动选择时，其他会话可能更新得更快，控制同一个对话建议固定使用 ID。

## 自定义 Steer 文案

~~~sh
# 设置全局默认值。只改文案，不会开启任何提醒。
quota-steer message --global '额度已到下限，请保存进度，简述已完成和待办事项，然后结束。'
quota-steer message --global             # 查看默认文案
quota-steer message --global --reset     # 恢复内置文案

# 只对一个会话生效。这里用 --latest，也可以固定为 -t 会话ID。
quota-steer set 40 --latest -m '请运行最后一次检查，保存当前改动并结束。'
quota-steer message --latest '请尽快结束，列出尚未验证的部分。'
quota-steer message --latest             # 查看当前生效文案及来源
quota-steer message --latest --reset     # 取消会话覆盖，继承全局文案
quota-steer test --latest                # 在临时目录中演练，不给真实会话发消息
~~~

会话文案优先于全局文案，未设置时采用内置原话。文案允许换行，最多 2000 个字符，不能是空白或插件自身的控制命令。建议用单引号包裹普通文本，不要写入敏感信息。文案会保存到本机，触发时也会出现在模型上下文和会话记录里。

触发前修改文案，下一次检查就能使用新值。单改文案不会开启监控，也不会重发已经触发的提醒。再次执行 `set` 重新启用时会保留该对话文案。`off` 同时清除本对话文案和下限，不影响全局默认值。若多条对话同时活动，建议使用 `-t` 固定目标。

`quota-steer test` 模拟周额度 45% → 40% → 39%，固定测试 40% 下限。它会检查仅在 40% 触发一次。没有指定会话或环境变量时使用全局文案。该命令不连接模型，也不验证安装和信任状态，后者请使用 `quota-steer doctor` 检查。升级插件脚本可能需要重新在 `/hooks` 中确认信任，日常修改配置不需要。

## 也可以直接在 Codex 对话中发命令

单独发送 `quota-steer 40`、`quota-steer status` 或 `quota-steer off`。看到「额度收尾」的本地反馈即表示指令被接收。界面显示 blocked 表示这条配置消息已被本地拦截。若收到普通模型回复，请用 `quota-steer doctor` 检查，重新打开会话后再试。新会话可能暂时没有读数，插件会在工作期间继续检查。

| 单独发一条消息 | 效果 |
| --- | --- |
| `额度下限 40` | 周额度剩余 ≤ 40% 时提醒。也接受 `40%` |
| `额度下限 25 5h` | 5 小时额度剩余 ≤ 25% 时提醒 |
| `额度下限 15 任一` | 5 小时和周额度里，任一个有效读数剩余 ≤ 15% 时提醒 |
| `额度状态` | 查询本对话是否开启、已提醒或在等待有效读数 |
| `关闭额度提醒` | 清除本对话的设置 |

阈值是 1–99 的整数。重复设置会覆盖旧值。每次设置仅提醒一次，之后继续工作不会重复打断。需要再次监控时重新设置即可。设置时若读数已经到线，下一次普通请求会收到提醒。英文命令为 `quota-steer 40 [weekly/5h/any]`、`quota-steer status`、`quota-steer off`。

## 触发时机和限制

- 只检查当前会话的本机 Codex 额度。在普通消息提交、受支持的工具调用前后检查，不启动后台轮询。长时间纯推理、长命令、其他会话的消耗、记录落盘延迟都可能让提醒晚到。如果这轮在下一次检查前已结束，不会另起一轮追发。
- 读取会话记录末尾最多 8 MiB 内最新的 `event_msg / token_count / rate_limits`。只处理 `codex` 额度，按 300 和 10080 分钟识别窗口，剩余值等于 100 减已用百分比。对话没有兼容记录、读数超过 15 分钟或重置时间已过时，继续等待，不把缺失当成 0%。不读取登录文件，不上传对话。
- 工具调用时，若已有同用户本地 App Server 控制套接字，使用 `turn/steer`，同时绑定当前对话和当前轮次。收到匹配的 `turnId` 后记为「原生 Steer」。未获确认时或普通消息提交时，用 Hook 的 `additionalContext` 将原话加入模型上下文，界面可能没有用户消息气泡。极少数情况下服务端已接收但响应丢失，回退可能导致重复提醒。
- 不拦截工作工具，不强制终止、不自动续跑、不重置或购买额度。插件保存自定义文案、对话标识对应的阈值、窗口、提醒状态和锁文件，保存在 Codex 提供的 `PLUGIN_DATA` 目录。上游会话记录格式可能变化。若持续显示「尚无有效读数」，请先用 `额度状态` 核实，勿依赖提醒。

## 验证与卸载

在本目录运行 `python3 -I -B -m unittest discover -s tests -v`。使用临时目录和合成数据，无需登录，不调用模型。测试涵盖 45% → 40%、直接跌破、按窗口识别、读数过期、原生回执校验、并发和一次性触发。

源码安装的用户卸载时运行 `bash install.sh --remove`。卸载仅移除本插件、配套命令链接和专用的本地市场，Codex 可能保留历史状态。若需要清除某个对话的设置，先在该对话发送 `关闭额度提醒`。

基于 [BrumeLight 的 Capacity Guard](https://github.com/brumelight/codex-capacity-guard) 的插件结构改造，保留 MIT 许可。实现参考 [插件打包](https://developers.openai.com/plugins/build/plugins)、[Codex Hooks](https://developers.openai.com/codex/hooks/) 和 [App Server](https://developers.openai.com/codex/app-server/)。
