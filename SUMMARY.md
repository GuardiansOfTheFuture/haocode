# HaoCode 开发指南

[工作台使用说明](README.md) · [前端开发](frontend/README.md) · [GitHub 仓库](https://github.com/GuardiansOfTheFuture/haocode-agent) · [持续集成](https://github.com/GuardiansOfTheFuture/haocode-agent/actions/workflows/ci.yml)

HaoCode 的界面和执行进程可以分开运行。Vue 通过 HTTP 创建任务，FastAPI 在后台执行，用 WebSocket 把最新状态推送给当前会话。关闭浏览器标签页只会断开订阅。关闭承载后端的桌面应用会终止正在运行的任务。

## 先找到要改的模块

```mermaid
flowchart TB
    UI["Vue 工作台 · 浏览器或桌面窗口"]
    API["FastAPI · 项目与请求校验"]
    Jobs["Runs · 会话、排队与审批"]
    Store[("SQLite · 会话与定时任务")]
    Agent["任务上下文与模式"]
    UI <-->|HTTP / WebSocket| API
    API --> Jobs
    API --> Files["文件读写与 Git"]
    API <--> Shell["交互式终端"]
    Jobs <--> Store
    Jobs --> Agent
    Agent --> CLI["Codex CLI · App Server"]
    Agent --> Providers["LangChain · 模型适配器"]
    Providers --> Tools["文件工具与命令审批"]
```

| 需求 | 实现入口 | 对应测试 |
| --- | --- | --- |
| 添加会话操作或改变任务状态 | [server.py](src/agent/server.py)、[runs.py](src/agent/runs.py)、[sqlite_repo.py](src/agent/db/sqlite_repo.py) | [test_runs.py](tests/test_runs.py) |
| 修改 Codex 线程、事件或权限处理 | [codex_runtime.py](src/agent/core/codex_runtime.py) | [test_codex_runtime.py](tests/test_codex_runtime.py) |
| 接入其他模型或调整上下文 | [llm.py](src/agent/core/llm.py)、[orchestrator.py](src/agent/core/orchestrator.py) | [test_orchestrator.py](tests/test_orchestrator.py) |
| 添加助手工具 | [registry.py](src/agent/tools/registry.py) | [test_tools.py](tests/test_tools.py) |
| 修改文件边界、搜索或并发保存 | [file_ops.py](src/agent/file_ops.py)、[workspace.py](src/agent/workspace.py) | [test_file_ops.py](tests/test_file_ops.py)、[test_workspace.py](tests/test_workspace.py) |
| 调整差异、暂存、提交和工作树 | [git_api.py](src/agent/git_api.py) | [test_git_api.py](tests/test_git_api.py) |
| 排查终端输入、窗口尺寸或清理 | [terminal.py](src/agent/terminal.py) | [test_terminal.py](tests/test_terminal.py) |

## 跟踪一次请求

1. **确定项目。** `POST /api/project/open` 接收本机目录，返回规范化的绝对路径。后续 HTTP 请求用 `X-HaoCode-Root` 传递经 `encodeURIComponent` 编码的路径。后端只接受已打开的目录，没传请求头时使用默认项目。
2. **发起任务。** `POST /api/run` 返回会话 ID。传入 `?thread=<id>` 可继续已有会话。服务先保存初始记录，再为该轮创建异步任务。
3. **订阅状态。** `GET /api/threads/{id}` 返回历史、最新轮次和队列。`/ws/chat?root=…&thread=…` 推送轮次快照。客户端用轮次 ID 替换同一条回复，避免重连后文本重复。
4. **处理审批。** 需要授权时，轮次进入 `waiting`。客户端向 `POST /api/threads/{id}/approve` 提交本次请求 ID 与 `allow`。过期、重复或不匹配的审批不会执行。等待 15 分钟后按拒绝处理。
5. **结束或继续。** `done` 表示本轮正常结束，会触发下一条排队任务。`error` 和 `stopped` 会清空队列。主动停止使用 `POST /api/threads/{id}/cancel`。

## 两种执行路径

**Codex CLI** 通过标准输入输出连接本机 [App Server](https://developers.openai.com/codex/app-server/)。每轮创建临时线程，并检查返回的沙箱和审批策略。提问、计划和审查请求只读沙箱，执行模式请求工作区写入沙箱。取消任务时先尝试中断当前轮次，再清理子进程。

**MiMo、OpenAI、Anthropic 和 Ollama** 通过 LangChain 绑定工具。只读模式提供读取、列目录和文本搜索。执行模式额外提供写文件、替换文本和命令执行。写入前会核对审批时看到的原文与目标内容。如果审批期间磁盘文件发生变化，助手需要重新读取。命令通过本机 Shell 运行，默认超时 30 秒，上限 120 秒。

> [!WARNING]
> 仅在可信本机使用。服务绑定回环地址，并校验 Host 与浏览器来源。它没有多用户认证。工作目录不会限制已批准的 Shell 命令可访问哪些文件。

## 数据和上下文

| 内容 | 存放位置或限制 |
| --- | --- |
| 项目、会话、轮次和自动化 | 默认写入 `data/agent.db`，可用 `AGENT_SQLITE_PATH` 修改。一个数据库只运行一个后端进程。 |
| 队列和待审批请求 | 由进程内的 `Runs` 管理。重启时遗留的运行或等待记录会标记为已停止。 |
| 模型的近期对话 | 从最近 12 轮提取提问和回复，保留末尾至多 40,000 个字符。完整历史可在界面查看。 |
| 附件 | 每轮最多 10 项，选区或正文合计最多 120,000 个字符。历史记录中的附件只保留路径和行号。 |
| 审查预览 | 最多检查前 40 个变更文件，预览合计最多 50,000 个字符。跳过二进制和部分常见凭证文件。 |
| 自动化 | 调度器每 15 秒检查一次到期记录。执行间隔最短 5 分钟，只支持只读任务，不接受附件和技能。 |

回复和工具输出本身可能包含源码与敏感内容。分享数据库、日志或截图前，请检查实际内容。

## 本地验证

在仓库根目录使用已激活的虚拟环境。依赖和运行环境见[快速启动](README.md#快速启动)。

```bash
python -m pip install -e ".[dev]"
python -m ruff check src tests launch.py
python -m pytest -q
npm --prefix frontend ci
npm --prefix frontend run build:check
```

单元与集成测试使用临时目录、临时 Git 仓库和本机模拟服务。OpenAI 兼容性用例会在回环地址启动模拟的流式接口，无需外部账号。Git 和终端用例会实际创建进程。

需要验证完整交互时，先安装 Chrome 并构建前端，再运行以下命令。

```bash
python -m pip install -e ".[dev,browser]"
python tests/browser_smoke.py
```

脚本会验证计划、批准前不落盘、刷新后继续审批、排队、Git 差异、文件附件、会话分叉、自动化和真实终端。截图保存在 `output/`。文档中展示的图片单独存放在 [docs/images](docs/images)。

[GitHub Actions](.github/workflows/ci.yml) 在拉取请求和向主分支推送时运行，覆盖 Python 3.11、3.12 的检查与测试，以及 Node.js 22 的前端类型检查和打包。浏览器和原生窗口需要另行验证。
