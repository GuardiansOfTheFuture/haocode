# HaoCode

[![CI](https://github.com/GuardiansOfTheFuture/haocode-agent/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/GuardiansOfTheFuture/haocode-agent/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-25855a)](LICENSE)

HaoCode 是一款在本机运行的中文 AI 编程工作台。打开一个 Git 仓库，选中几行代码向助手提问，让它实施修改，再在会话旁检查差异、运行测试和提交代码。

[快速启动](#快速启动) · [连接模型](#连接模型) · [图解一次修复](#图解一次修复) · [自动化](#自动化) · [开发指南](SUMMARY.md)

![HaoCode 浅色首页，左侧按项目显示会话，中间可选择执行模式、模型和分支](docs/images/workbench.png)

## 快速启动

准备好 **Python 3.11+、Node.js 22.12+ 或 24、npm 和 Git**。首次安装先获取源码。

```bash
git clone https://github.com/GuardiansOfTheFuture/haocode-agent.git
cd haocode-agent
```

### Windows 桌面窗口

在 PowerShell 中运行以下命令。桌面窗口需要 WebView2。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[desktop]"
npm --prefix frontend ci
npm --prefix frontend run build:check
.\start-haocode.cmd
```

以后双击 [start-haocode.cmd](start-haocode.cmd) 即可启动。若想在浏览器中使用，关闭桌面窗口后运行 `.\.venv\Scripts\python.exe -m agent`。

### macOS 或 Linux 浏览器

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
npm --prefix frontend ci
npm --prefix frontend run build:check
python -m agent
```

打开 [http://127.0.0.1:8000](http://127.0.0.1:8000)。如果 8000 端口已占用，在已激活的虚拟环境中运行 `python -m agent --port 8010`，然后访问 [8010 端口](http://127.0.0.1:8010)。

**先试试打开项目。** 点击左侧「项目」旁的文件夹图标。桌面版可以选择文件夹，浏览器里填写本机完整路径。打开包含 `.git` 的仓库根目录后，输入框下方会显示分支。即使还没连接模型，也能编辑文件、使用终端和检查 Git 变更。

## 连接模型

打开左下角「设置」，选择一项服务。模型名称可以直接输入，请填写你的账号或本机实际可用的模型。

| 服务 | 准备工作 |
| --- | --- |
| Codex CLI | 在本机安装并登录 Codex CLI，确认 `codex --version` 可用。模型名留空可沿用 CLI 默认值。 |
| MiMo | 在设置里输入密钥，或配置 `AGENT_MIMO_API_KEY`。自定义地址使用 `AGENT_MIMO_BASE_URL`。 |
| OpenAI 或兼容接口 | 配置 `AGENT_OPENAI_API_KEY`。使用兼容服务时再指定 `AGENT_OPENAI_BASE_URL`。 |
| Anthropic | 配置 `AGENT_ANTHROPIC_API_KEY`，选择支持工具调用的模型。 |
| Ollama | 先启动本地服务，填写已安装且支持工具调用的模型名。默认地址为 `http://localhost:11434`。 |

设置页输入的密钥只在当前后端进程内有效。要长期保存，请把 [.env.example](.env.example) 复制为仓库根目录的 `.env`，设置 `AGENT_DEFAULT_PROVIDER`、`AGENT_DEFAULT_MODEL` 及对应的密钥，重启服务。请勿将 `.env` 提交到 Git。

> [!IMPORTANT]
> 工作台运行在本机。发送任务时，所选模型服务会收到任务、相关代码片段、近期对话和工具结果。使用远程服务前，请确认项目允许发送这些内容。模型调用可能产生费用。

## 图解一次修复

以下截图来自一个临时的 Python 示例项目 `notes-cli`。标有「本地示例」的回复由脚本模拟，编辑器、文件审批、测试命令和 Git 差异均来自实际运行的工作台。

### 1. 选中代码，定位原因

输入标签 `work, idea, work`，去重后得到的却是 `idea, work`。在右上角打开「文件」，选中 `tags.py` 第 6 至 9 行，点击「附加 L6–9」。切到「提问」模式，发送问题。

> 为什么标签会自动排序？

![会话附加了 tags.py 第 6 至 9 行，右侧编辑器高亮了排序和去重代码](docs/images/editor.png)

输入框也支持用 `@` 查找文件。想先看看方案，可以单独输入 `/plan` 并按 Enter 切换模式，然后描述需求。

| 模式 | 适合的任务 | 会修改项目吗 |
| --- | --- | --- |
| 提问 `/ask` | 解释代码，追踪函数调用 | 只读 |
| 计划 `/plan` | 拆分实现步骤，列出风险和验收条件 | 只读，点击「执行计划」后进入执行模式 |
| 审查 `/review` | 检查暂存区和工作区的变更，查找回归 | 只读 |
| 执行 `/agent` | 修改文件、运行命令和测试 | 可写，权限取决于引擎 |

### 2. 检查修改，再允许执行

选择「执行」，把原先的问题改写成能验证的要求。

> 标签去重时保留首次出现的顺序。输入 `work, idea, work` 应得到 `work, idea`。保留过滤空标签的行为，并运行现有测试。

下图中，删除行使用 `sorted` 排序，新增行改用 `dict.fromkeys` 保留第一次出现的位置。检查文件名和增删行后，选择「允许一次」或「拒绝」。

<img src="docs/images/approval.png" width="720" alt="写入审批卡片预览标签去重算法的一行改动，底部提供允许一次和拒绝两个操作">

- **Codex CLI** 在执行模式下可直接在工作区沙箱内编辑代码和运行命令。需要额外授权时，会话会显示请求。请核对命令、工作目录和权限范围。
- **其他模型** 通过 HaoCode 工具逐次申请编辑和命令权限。批准的命令使用当前系统用户的权限，可能访问项目目录以外的资源。
- **手动终端** 直接运行你输入的命令。停止助手任务不会撤销已经写入的文件。

### 3. 查看测试结果，提交选定文件

点开「已调用工具」核对命令输出。再打开右上角「变更」，展开文件看差异。点击文件旁的 **＋** 暂存，或用 **−** 取消暂存。填写提交说明后，按钮会显示将提交的文件数量。

![深色工作台左侧显示两项测试通过，右侧 Git 面板用红绿两行标出了 tags.py 的修改并准备提交](docs/images/git-review.png)

这一步创建的是**本地提交**。推送到远端或发起拉取请求，可使用内置终端或已有的 Git 工具。

## 同时处理多个任务

- **继续当前任务**　运行中按 Enter 可以排队追加请求，最多 5 条。当前轮次成功后按顺序发送。停止、失败或退出服务会清空队列。
- **尝试另一种方案**　在已完成的回复下点击「从这里分叉会话」。新会话保留该点之前的对话，仍然使用同一个项目目录。
- **隔离代码修改**　要同时开发两个功能，打开「变更」里的分支菜单，输入新分支名并选择「新建工作树」。工作树从当前提交创建在仓库同级目录，原目录的未提交改动留在原处。
- **复用项目规范**　将可信的说明写在 `.agents/skills/<名称>/SKILL.md` 或 `.codex/skills/<名称>/SKILL.md`，从「技能」面板选中后附加到本轮任务。

## 自动化

在「自动化」中点击「新建自动化」，填写名称、任务说明、模式和分钟间隔。比如设为 `1440` 分钟，第一次会在创建约 24 小时后执行。想先检查效果，可以点「立即运行」。

<img src="docs/images/automation.png" width="420" alt="创建每日代码审查任务，模式选择审查，运行间隔设为 1440 分钟">

自动化支持提问、计划和审查，每次产生一条独立会话。最短间隔为 5 分钟，**本地后端需要保持运行**。服务重启后，到期任务会补跑一次。同一自动化的上一轮尚未结束时不会重复启动。

## 常见问题

<details>
<summary>为什么能打开工作台，却无法发起 AI 任务？</summary>

打开「设置」核对服务、模型名和密钥。检测到 Codex CLI 只说明程序可执行，还要确认本机已登录、模型可用且沙箱配置符合当前模式。使用 Ollama 时请先启动本机服务。

</details>

<details>
<summary>文件被其他程序修改后，怎么保留我的编辑？</summary>

点击编辑器工具栏的「对比磁盘版本」，核对磁盘内容与当前缓冲区。完成合并后选择「保存合并结果」。编辑器支持最大 2 MiB 的 UTF-8 文本。关闭窗口前请保存修改。

</details>

<details>
<summary>会话保存在哪里？刷新后还能继续吗？</summary>

默认保存在 `data/agent.db`。刷新页面会重新连接仍在运行的任务。重启后端会中断活动任务，已保存的记录仍可查看。请勿让多个后端同时使用同一个数据库，也不要把本机服务暴露到公网。

</details>

## 开发与贡献

[架构与测试](SUMMARY.md) · [前端开发与快捷键](frontend/README.md) · [问题反馈](https://github.com/GuardiansOfTheFuture/haocode-agent/issues) · [MIT 许可证](LICENSE)
