# HaoCode

一个运行在自己电脑上的中文 AI 编程工作台。打开本地仓库，即可在会话旁编辑代码、查看 Git 差异、执行命令和运行测试。支持浏览器和 pywebview 原生窗口。

## 快速开始

使用 Python 3.11 及以上版本、Node.js 22.12+ 或 24、npm 和 Git。在仓库根目录执行以下命令。

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[desktop,dev]"
npm --prefix frontend ci
npm --prefix frontend run build:check
.\start-haocode.cmd
```

此后可直接双击 [start-haocode.cmd](start-haocode.cmd)。默认端口为 8000，Windows 原生窗口使用 WebView2。更新前端后请重新构建。

### 浏览器

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
npm --prefix frontend ci
npm --prefix frontend run build:check
python -m agent
```

打开 [本机工作台](http://127.0.0.1:8000)。Windows 上也可在完成安装和构建后运行 `.\.venv\Scripts\python.exe -m agent`。端口占用时可用 `python -m agent --port 8010`。同一个数据库请只运行一个后端进程。

## 第一次使用

1. 点左侧「项目」旁的文件夹图标。桌面窗口可选择目录，浏览器里填写本机文件夹的完整路径。要用 Git 面板，请直接打开仓库根目录。
2. 通过「设置」选择模型服务。未配置模型时仍能使用编辑器、Git 和终端。
3. 点击「了解项目」或输入 `/plan` 并按回车切换到计划模式。输入 `@` 引用项目文件，也可在编辑器选中代码后点击「附加」。
4. 审阅计划，再点「执行计划」。在会话中查看工具活动、审批请求、执行结果和用量。执行时继续发送可排队，切换会话不会停止任务。
5. 点右上角「变更」，按文件检查增删行。点击文件旁的加号暂存，填写提交说明后仅提交暂存区。推送、拉取和创建远程 PR 需通过终端或已有的 Git 工具操作。

## 模型与权限

[.env.example](.env.example) 可复制为仓库根目录下的 `.env`。配置项使用 `AGENT_` 前缀，改完需重启服务。设置页中填写的 API Key 仅在当前后端进程有效，浏览器只记录外观、模型选择、最近项目和会话标识。

| 服务 | 配置方式 |
| --- | --- |
| Codex CLI | 安装并登录本机的 Codex CLI，确保 `codex` 在 PATH 内。可留空模型名沿用 CLI 配置，也可指定模型与推理强度。 |
| MiMo | 设置 `AGENT_MIMO_API_KEY`，可自定义 `AGENT_MIMO_BASE_URL`。 |
| OpenAI 或兼容服务 | 设置 `AGENT_OPENAI_API_KEY`，兼容服务再指定 `AGENT_OPENAI_BASE_URL`。 |
| Anthropic | 设置 `AGENT_ANTHROPIC_API_KEY` 和可用模型名称。 |
| Ollama | 先启动本地服务并准备支持工具调用的模型，默认连接 `http://localhost:11434`。 |

未配置服务时，若检测到本机 Codex CLI，会在首次使用时优先选中它。检测到程序不代表登录、模型或额度可用。服务和模型需由使用者自行授权，调用可能产生费用。

| 模式 | 行为 |
| --- | --- |
| 提问 `/ask` | 只读探索代码和回答问题 |
| 计划 `/plan` | 只读调研，生成实施与测试方案 |
| 审查 `/review` | 将本地暂存与未暂存的文本变更预览附加给模型，最多扫描前 40 个变更文件，预览合计最多 50,000 个字符 |
| 执行 `/agent` | 使用所选引擎的编辑与命令工具 |

- **Codex CLI** 通过 [App Server 协议](https://developers.openai.com/codex/app-server/) 使用本机登录。每轮启动临时线程，HaoCode 提供近期对话。只读模式请求只读沙箱，执行模式请求工作区写入沙箱，沙箱内的修改和命令可以直接执行。额外权限请求需在会话里确认。若本机未启用相应沙箱，任务会报错。
- **其他模型** 使用 LangChain 工具。只读模式仅提供列目录、搜索和读取。执行时逐次审批文件编辑和命令，文件审批会展示差异并在写入前重新核对内容。批准的命令在本机当前用户权限下运行，工作目录不限制命令的访问范围。
- **终端** 是真实 Shell，使用 Windows ConPTY 或 Unix PTY，直接执行输入的命令。仅在可信本机使用。服务默认绑定回环地址，拒绝跨站浏览器请求，没有多用户认证，请勿部署到公网。
- **数据** 默认存储于 `data/agent.db`。历史、工具结果和自动化说明可能含代码或敏感信息。对话会向本轮所选服务发送任务、相关上下文及最近最多 12 轮的部分对话。工具和审查预览会跳过若干常见凭证文件，仍需自行确认项目和模型服务可信。停止任务不会自动回滚已写入的文件。

## 工作流

- **会话** 支持全文搜索、重命名、置顶、归档、恢复和从任意已完成的回复处分叉。一个会话同时运行一轮，最多排队 5 条。队列仅在服务进程内保存，当前任务停止、失败或服务退出时清空。刷新页面可重新连接运行中的任务。
- **多项目** 不同会话可并行。若同时编辑同一仓库，请通过分支菜单创建独立工作树。工作树从当前提交建立在仓库的同级目录，原目录的未提交修改不会被复制。
- **文件** 支持按名称和内容查找、创建目录、多标签、对比磁盘版本与保存合并结果。编辑器处理最大 2 MiB 的 UTF-8 文本，写入前会核对磁盘内容。请先保存未提交的编辑缓冲再关闭窗口。
- **技能** 从项目内的 `.agents/skills/<名称>/SKILL.md` 或 `.codex/skills/<名称>/SKILL.md` 读取说明，点击选中后作为本次请求的上下文。只使用已检查且可信的技能。
- **自动化** 支持按固定分钟间隔执行只读任务、立即运行、暂停、恢复和删除。每次生成独立会话。调度依赖本机后端运行，重启后到期任务补跑一次，不重叠启动同一任务。

## 快捷键

| 操作 | 快捷键 |
| --- | --- |
| 新建会话、搜索、收起侧栏 | Ctrl N、Ctrl K、Ctrl B |
| 打开项目、文件面板、终端 | Ctrl O、Ctrl P、Ctrl + 反引号 |
| 发送或排队、换行 | Enter、Shift Enter |
| 编辑器保存、附加文件或选区 | Ctrl S、Ctrl L |

部分浏览器会拦截系统级快捷键，所有操作也可以通过界面完成。

## 开发与验证

```bash
python -m ruff check src tests launch.py
python -m pytest -q
npm --prefix frontend run build:check
```

前端热更新见 [frontend/README.md](frontend/README.md)。可选的端到端测试需要本机 Chrome 和 `pip install -e ".[browser,dev]"`。构建前端后运行 `python tests/browser_smoke.py`，脚本会创建临时 Git 仓库与数据库，用模拟模型验证计划、审批、重连、文件、Git、分叉、自动化与终端，在 `output/` 下生成界面截图。

[MIT License](LICENSE)
