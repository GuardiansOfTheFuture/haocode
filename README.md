# AI Coding Agent

基于 **LangChain + LangGraph + MiMo** 的桌面端 AI 编程助手，Codex/Copilot 风格 UI。

## 功能特性

- **Monaco Editor** — VS Code 同款代码编辑器，语法高亮、行号、多标签
- **AI 对话** — 右侧 AI 面板，支持多轮对话
- **代码 Diff** — AI 修改代码后内嵌 Diff 对比卡片，一键 Apply/Revert
- **文件管理** — 树形文件浏览器，右键菜单（新建、删除、重命名、AI 分析）
- **多模型支持** — MiMo、OpenAI、Anthropic、Ollama
- **WebSocket 实时通信** — 流式 AI 响应
- **原生窗口** — pywebview 桌面应用

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + Naive UI + Monaco Editor |
| 后端 | FastAPI + LangChain + LangGraph |
| 桌面壳 | pywebview（后续可切 Tauri） |
| 默认模型 | MiMo-v2.5-Pro（小米） |

## 快速开始

### 1. 安装依赖

```bash
# 创建虚拟环境
python -m venv .venv
.venv\Scripts\activate    # Windows
# source .venv/bin/activate  # Linux/Mac

# 安装 Python 依赖
pip install -e .

# 安装前端依赖
cd frontend
npm install
npm run build
cd ..
```

### 2. 配置 API Key

```bash
# 复制配置模板
cp .env.example .env

# 编辑 .env，填入你的 API Key
AGENT_MIMO_API_KEY=your-api-key-here
```

### 3. 启动

```bash
# 原生窗口模式
python run.py

# 或纯后端模式（浏览器访问 http://localhost:8000）
python -m agent
```

## 项目结构

```
ai-coding-agent/
├── launch.py                  # 启动入口（原生窗口）
├── run.py                     # pywebview 启动脚本
├── .env.example               # 配置模板
├── pyproject.toml             # Python 项目配置
│
├── src/agent/                 # Python 后端
│   ├── __main__.py            # python -m agent 入口
│   ├── server.py              # FastAPI 服务 + WebSocket
│   ├── core/
│   │   ├── config.py          # pydantic-settings 配置
│   │   ├── llm.py             # LangChain ChatModel 工厂
│   │   ├── graph.py           # LangGraph Agent 图
│   │   ├── state.py           # Agent 状态定义
│   │   └── runner.py          # Agent 运行器
│   ├── tools/
│   │   └── file_ops.py        # 文件读写工具
│   └── db/
│       ├── base.py            # 抽象 Repository
│       ├── sqlite_repo.py     # SQLite 实现
│       └── factory.py         # 工厂函数
│
├── frontend/                  # Vue 3 前端
│   ├── src/
│   │   ├── App.vue            # 主布局（左编辑器 + 右 AI 面板）
│   │   └── components/
│   │       ├── EditorPanel.vue   # Monaco 编辑器 + 文件树
│   │       ├── AIPanel.vue       # AI 对话 + Diff 面板
│   │       ├── FileExplorer.vue  # 文件浏览器
│   │       ├── DiffView.vue      # Monaco Diff 对比
│   │       └── StatusBar.vue     # 状态栏
│   ├── src-tauri/             # Tauri 配置（可选）
│   └── dist/                  # 构建产物
│
└── tests/                     # 测试
```

## 配置说明

在 `.env` 文件中配置：

| 变量 | 说明 | 默认值 |
|---|---|---|
| `AGENT_DEFAULT_PROVIDER` | 模型提供商 | `mimo` |
| `AGENT_DEFAULT_MODEL` | 模型名称 | `mimo-v2.5-pro` |
| `AGENT_MIMO_API_KEY` | MiMo API Key | - |
| `AGENT_MIMO_BASE_URL` | MiMo API 地址 | `https://token-plan-cn.xiaomimimo.com/v1` |
| `AGENT_OPENAI_API_KEY` | OpenAI API Key | - |
| `AGENT_ANTHROPIC_API_KEY` | Anthropic API Key | - |
| `AGENT_OLLAMA_BASE_URL` | Ollama 地址 | `http://localhost:11434` |

## 开发模式

```bash
# 前端开发服务器（热更新）
cd frontend
npm run dev

# 后端开发服务器
python -m agent
```

前端开发服务器会代理 `/api` 和 `/ws` 请求到后端 `http://localhost:8000`。

## License

MIT
