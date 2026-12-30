# HaoCode - AI Coding Agent

**LangChain + LangGraph 桌面端 AI 编程助手**

[![CI](https://github.com/GuardiansOfTheFuture/haocode-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/GuardiansOfTheFuture/haocode-agent/actions/workflows/ci.yml) [![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![Python](https://img.shields.io/badge/Python-3.11+-green.svg)](https://www.python.org/downloads/) [![Vue](https://img.shields.io/badge/Vue-3.x-brightgreen.svg)](https://vuejs.org/)

> 对标 Claude Code / Cursor 的开源桌面端 AI 编程助手，支持自然语言交互、代码编辑、文件管理、AI 对话、代码 Diff 对比。

---

## ✨ 功能特性

- **AI 对话** - ReAct Agent + WebSocket 流式输出
- **代码编辑** - Monaco Editor（VS Code 同款），多标签页
- **代码 Diff** - 自动生成，支持应用/回滚
- **文件管理** - 树形视图，右键菜单
- **终端** - Xterm.js + WebSocket
- **任务规划** - LLM 驱动的任务分解
- **多模型支持** - MiMo / OpenAI / Anthropic / Ollama
- **原生窗口** - pywebview / Tauri
- **数据库** - SQLite / MySQL（Repository 模式）

---

## 🛠️ 技术栈

| 层级 | 技术 | 说明 |
|---|---|---|
| **前端框架** | Vue 3 + TypeScript | Composition API + 响应式 UI |
| **UI 组件库** | Arco Design Vue | 字节跳动出品，企业级组件 |
| **代码编辑器** | Monaco Editor | VS Code 同款编辑器 |
| **CSS 框架** | Tailwind CSS | 原子化 CSS |
| **构建工具** | Vite | 快速开发构建 |
| **后端框架** | FastAPI | 异步 Python Web 框架 |
| **AI 框架** | LangChain + LangGraph | Agent 编排 + ReAct 循环 |
| **默认模型** | MiMo-V2.5-Pro | 小米大模型，OpenAI 兼容协议 |
| **桌面壳** | pywebview / Tauri | 原生窗口，轻量级 |
| **数据库** | SQLite / MySQL | Repository 模式抽象 |
| **配置管理** | pydantic-settings | 类型安全，.env 支持 |

---

## 📁 项目结构

```
haocode-agent/
├── src/agent/               # Python 后端
│   ├── core/                # Agent 核心逻辑
│   ├── db/                  # 数据库层
│   ├── tools/               # AI 工具注册
│   ├── server.py            # FastAPI + WebSocket
│   └── __main__.py          # CLI 入口
├── frontend/                # Vue 3 前端
│   ├── src/
│   │   ├── components/      # UI 组件
│   │   ├── views/           # 页面视图
│   │   ├── stores/          # Pinia 状态管理
│   │   └── services/        # WebSocket 服务
│   ├── src-tauri/           # Tauri 桌面壳
│   └── package.json
├── tests/                   # 测试目录
├── pyproject.toml           # Python 项目配置
├── launch.py                # 一键启动脚本
└── README.md
```

---

## 🚀 快速开始

### 1. 安装后端依赖

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 2. 配置环境变量

复制示例文件，再填入你的 API Key（所有变量都带 `AGENT_` 前缀，
不带前缀的变量不会被读取）：

```bash
cp .env.example .env
```

```env
# 默认使用 MiMo（与代码默认值一致）
AGENT_DEFAULT_PROVIDER=mimo
AGENT_DEFAULT_MODEL=mimo-v2.5-pro
AGENT_MIMO_API_KEY=your_api_key

# 也可以改用 OpenAI / Anthropic / 本地 Ollama，见 .env.example 中的注释
# AGENT_DEFAULT_PROVIDER=openai
# AGENT_OPENAI_API_KEY=your_api_key
```

> 没有配置任何 API Key 时，AI 对话会报错；先确认 `.env` 里
> 当前 provider 对应的 `AGENT_*_API_KEY` 已填写（Ollama 本地运行不需要 Key）。

### 3. 安装前端依赖

```bash
cd frontend && npm install
```

### 4. 启动项目

```bash
# 方式一：一键启动（推荐）
python launch.py

# 方式二：分别启动
# 后端
python -m agent

# 前端
cd frontend && npm run dev
```

启动后访问 http://localhost:5173

---

## 📖 使用说明

### AI 对话

在右侧面板输入自然语言指令，AI 会自动分析、执行工具并返回结果。

**示例指令：**
- "帮我读取 README.md"
- "在 main.py 中添加一个 hello 函数"
- "列出 src 目录下的所有文件"

### 代码 Diff

AI 修改文件后会自动生成 Diff 卡片，支持：
- **应用变更** - 将修改写入文件
- **回滚变更** - 撤销本次修改

---

## 🧩 支持的 AI 工具

| 工具 | 功能 |
|---|---|
| `read_file` | 读取文件内容，支持行号范围 |
| `write_file` | 写入文件，自动创建目录 |
| `replace_in_file` | 精确替换文件中的文本 |
| `search_files` | 使用 grep 搜索文件内容 |
| `list_directory` | 列出目录结构 |
| `execute_command` | 执行 Shell 命令 |

---

## 🔧 开发指南

### 运行测试

```bash
pip install -e ".[dev]"
pytest
```

### 代码检查

```bash
ruff check src/
ruff format src/
```

### 添加新工具

在 `src/agent/tools/` 下创建新工具文件，参考现有工具实现。

---

## 📄 License

MIT License - 详见 [LICENSE](LICENSE) 文件