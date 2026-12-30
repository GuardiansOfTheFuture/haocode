# AI Coding Agent — 项目总结文档

> 供其他 AI 协作参考，完整记录技术选型、架构设计、实现细节

---

## 一、项目概述

一个对标 Claude Code / Cursor 的桌面端 AI 编程助手，支持自然语言交互、代码编辑、文件管理、AI 对话、代码 Diff 对比。

**GitHub**: https://github.com/GuardiansOfTheFuture/haocode-agent.git

---

## 二、技术栈

| 层 | 技术 | 说明 |
|---|---|---|
| **前端框架** | Vue 3 + TypeScript | 响应式 UI，Composition API |
| **UI 组件库** | Arco Design Vue | 字节跳动出品，企业级组件 |
| **代码编辑器** | Monaco Editor | VS Code 同款编辑器 |
| **CSS 框架** | Tailwind CSS | 原子化 CSS |
| **构建工具** | Vite | 快速构建 |
| **后端框架** | FastAPI | 异步 Python Web 框架 |
| **AI 框架** | LangChain + LangGraph | Agent 编排 + ReAct 循环 |
| **默认模型** | MiMo-V2.5-Pro | 小米大模型，OpenAI 兼容协议 |
| **桌面壳** | pywebview | 原生窗口，轻量级 |
| **数据库** | SQLite（Repository 模式） | 可切换 MySQL |
| **配置管理** | pydantic-settings | 类型安全，.env 支持 |

---

## 三、架构设计

### 3.1 整体架构

```
┌─────────────────────────────────────────────────────────┐
│                    Vue 3 前端                            │
│  NavRail │ FileExplorer │ CodeCanvas │ AIAgentPanel     │
│                          │                               │
│                     WebSocket                            │
├──────────────────────────┼──────────────────────────────┤
│                    FastAPI 后端                          │
│  /ws/chat  │ /ws/terminal │ /api/file │ /api/files      │
│                          │                               │
│              LangGraph ReAct Agent                       │
│  agent_node ──▶ tool_node ──▶ agent_node (循环)         │
│                          │                               │
│              Tools: read_file, write_file, etc.          │
└──────────────────────────┴──────────────────────────────┘
```

### 3.2 ReAct Agent 循环

```
用户输入
    │
    ▼
┌─────────────────────────┐
│ Phase 1: AI 确认回复     │ ← 流式 token 输出
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Phase 2: 工具执行        │ ← read_file → write_file
│   tool_start → tool_end │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Phase 3: AI 收尾总结     │ ← 流式 token 输出
└──────────┬──────────────┘
           │
           ▼
       生成 Diff 卡片
```

### 3.3 WebSocket 消息协议

```typescript
// 服务端 → 客端
{ type: "token", content: string }           // 流式 token
{ type: "tool_start", name: string, args: {} } // 工具开始
{ type: "tool_end", name: string, result: string } // 工具结束
{ type: "diff", file: string, original: string, modified: string } // 代码变更
{ type: "error", message: string }            // 错误
{ type: "done" }                              // 完成
```

---

## 四、目录结构

```
ai-coding-agent/
├── run.py                     # 启动入口（FastAPI + pywebview）
├── pyproject.toml             # Python 项目配置
├── .env                       # API Key（不提交）
├── .env.example               # 配置模板
│
├── src/agent/                 # Python 后端
│   ├── __init__.py
│   ├── __main__.py            # python -m agent 入口
│   ├── server.py              # FastAPI 服务 + WebSocket
│   ├── core/
│   │   ├── config.py          # pydantic-settings 配置
│   │   ├── llm.py             # LangChain ChatModel 工厂
│   │   ├── graph.py           # LangGraph StateGraph
│   │   ├── state.py           # AgentState TypedDict
│   │   ├── agent_engine.py    # ReAct 循环引擎
│   │   └── task_planner.py    # 任务分解器
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── registry.py        # 工具注册中心
│   │   └── file_ops.py        # 文件操作工具
│   └── db/
│       ├── base.py            # 抽象 Repository
│       ├── sqlite_repo.py     # SQLite 实现
│       └── factory.py         # 工厂函数
│
├── frontend/                  # Vue 3 前端
│   ├── package.json
│   ├── vite.config.ts
│   ├── index.html
│   ├── src/
│   │   ├── main.ts            # 入口
│   │   ├── App.vue            # 主布局
│   │   ├── style.css          # 全局样式
│   │   └── components/
│   │       ├── NavRail.vue        # 左侧导航轨道
│   │       ├── FileExplorer.vue   # 文件树
│   │       ├── CodeCanvas.vue     # Monaco 编辑器
│   │       ├── AIAgentPanel.vue   # AI 对话面板
│   │       ├── DiffView.vue       # Diff 代码对比
│   │       ├── MonacoLoader.ts    # Monaco 加载器
│   │       └── StatusBar.vue      # 状态栏
│   └── src-tauri/             # Tauri 配置（可选）
│
├── data/
│   └── image/
│       ├── user.png           # 用户头像
│       └── ai.png             # AI 头像
│
└── tests/
    ├── test_config.py
    └── test_tools.py
```

---

## 五、核心模块详解

### 5.1 后端：FastAPI + LangGraph

**server.py** — FastAPI 服务入口
- `/ws/chat` — WebSocket AI 对话（流式 token + 工具调用）
- `/ws/terminal` — WebSocket 终端
- `/api/files` — 文件列表
- `/api/file` — 文件读写
- `/api/task/plan` — 任务规划

**agent_engine.py** — ReAct Agent 引擎
```python
class AgentEngine:
    async def run(self, user_input, callback):
        # Phase 1: 流式 token
        # Phase 2: 工具调用 (read_file → write_file)
        # Phase 3: 收尾总结
        # Diff 生成（仅限被写入的文件）
```

**graph.py** — LangGraph 状态图
```python
graph = StateGraph(AgentState)
graph.add_node("agent", agent_node)
graph.add_node("tools", ToolNode(tools))
graph.add_conditional_edges("agent", should_use_tools, {...})
```

**file_ops.py** — 文件工具
- `read_file` — 读取文件（纯净代码，无行号）
- `write_file` — 写入文件（校验格式，拒绝工具输出格式）
- `list_directory` — 列出目录
- `execute_command` — 执行命令
- `search_files` — 搜索文件

### 5.2 前端：Vue 3 + Arco Design

**App.vue** — 主布局
```
┌──────────────────────────────────────────────────────┐
│  [HaoCode] [File ▾] [Model] [●] [⚙]                │
├────┬──────────────────────────────┬──────────────────┤
│ 📁 │     CodeCanvas (Monaco)      │  AIAgentPanel    │
│    │                              │  (Chat + Diff)   │
│ 🔍 │                              │                  │
│    │                              │  [Read|Ref|Fix]  │
│ 🧠 │                              │  [________][Send]│
├────┴──────────────────────────────┴──────────────────┤
│  [● Connected] Terminal ▾ [Ln 1, Col 1] [Ready]     │
└──────────────────────────────────────────────────────┘
```

**AIAgentPanel.vue** — AI 对话面板
- 顶部：Agent 标题 + 状态 + 全屏按钮
- 中部：可滚动对话区（用户消息 / AI 消息 / 工具卡片 / Diff 卡片）
- 底部：固定输入框（胶囊按钮 + 输入框 + Send）

**CodeCanvas.vue** — 代码编辑器
- Monaco Editor（VS Code 同款）
- 多标签页
- 自动语法高亮

**FileExplorer.vue** — 文件树
- 树形展开/折叠（3 级嵌套）
- 文件类型图标（Python/JS/TS/JSON/HTML/CSS/Vue 等）
- 右键菜单（New File/Folder、Rename、Delete、Copy Path）
- 过滤 `__pycache__`、`.git` 等

**DiffView.vue** — Diff 对比
- 左右双栏对比
- 红色删除行 / 绿色新增行
- 行号 + 指示条
- Apply All / Revert 按钮

---

## 六、关键实现细节

### 6.1 流式输出

后端使用 `LangGraph astream_events()` 逐事件推送：
```python
async for event in graph.astream_events(input, version="v2"):
    if event["event"] == "on_chat_model_stream":
        await callback.on_token(chunk.content)
    elif event["event"] == "on_tool_start":
        await callback.on_tool_start(name, args)
```

前端 WebSocket 实时接收并追加到消息列表：
```javascript
ws.onmessage = (e) => {
    const data = JSON.parse(e.data)
    if (data.type === 'token') {
        lastMessage.content += data.content
    }
}
```

### 6.2 工具去重

防止重复工具调用：
```python
seen_tool_calls = set()
call_key = f"{tool_name}:{json.dumps(tool_input, sort_keys=True)}"
if call_key in seen_tool_calls:
    continue  # 跳过重复
```

### 6.3 Diff 生成

仅对被写入的文件生成 Diff：
```python
written_files = set()  # 只跟踪 write_file 的文件
# ...
if tool_name == "write_file":
    written_files.add(path)
# ...
for path in written_files:  # 只为写入的文件生成 Diff
    await callback.on_diff(path, original, current)
```

### 6.4 配置管理

使用 pydantic-settings，支持 .env 文件：
```python
class AppConfig(BaseSettings):
    default_provider: str = "mimo"
    mimo_api_key: str | None = None
    mimo_base_url: str = "https://token-plan-cn.xiaomimimo.com/v1"
    
    model_config = {"env_file": ".env", "env_prefix": "AGENT_"}
```

### 6.5 数据库抽象

Repository 模式，支持 SQLite/MySQL 切换：
```python
class AbstractRepository(ABC):
    def create_conversation(self, title): ...
    def add_message(self, message): ...
    def get_messages(self, conversation_id): ...

# 工厂
def create_repository(config) -> AbstractRepository:
    if config.db_type == "sqlite":
        return SQLiteRepository(config.sqlite_path)
```

---

## 七、启动方式

```bash
# 1. 安装依赖
cd frontend && npm install && npm run build && cd ..
uv pip install -e .

# 2. 配置 API Key
cp .env.example .env
# 编辑 .env 填入 AGENT_MIMO_API_KEY

# 3. 启动
python run.py  # 原生窗口
# 或
python -m agent  # 纯后端 (http://localhost:8000)
```

---

## 八、当前进度

| 阶段 | 状态 | 内容 |
|---|---|---|
| Phase 1 MVP | ✅ 完成 | 项目骨架 + 核心模块 + 基础 UI |
| Phase 2 UI | ✅ 完成 | Vue 3 + Monaco + 文件树 + 对话面板 + Diff |
| Phase 3 | ⏳ 待做 | 流式输出稳定性 + 终端集成 |
| Phase 4 | ⏳ 待做 | 会话持久化 + 任务规划 |
| Phase 5 | ⏳ 待做 | 设置面板 + PyInstaller 打包 |

---

## 九、已知问题

1. 文件切换时 Monaco 编辑器内容有时不更新（需修复模型切换逻辑）
2. AI 回复偶尔重复（系统提示词需进一步优化）
3. 终端 WebSocket 连接偶尔断开（需增加重连机制）

---

## 十、后续计划

1. **流式输出优化** — 确保每个 token 实时显示
2. **终端集成** — xterm.js + WebSocket 终端
3. **会话持久化** — SQLite 保存对话历史
4. **任务规划** — LangChain Chain 分解任务步骤
5. **设置面板** — 模型切换、API Key 管理
6. **PyInstaller 打包** — 单 exe 发布
