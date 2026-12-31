# HaoCode 前端开发

[返回项目首页](../README.md) · [后端架构与测试](../SUMMARY.md)

前端使用 Vue 3、TypeScript 和 Vite。主视图按项目组织会话，编辑器、Git 面板和终端按需加载。下图展示了从编辑器选中代码后，文件名和行号出现在会话里的效果。

![工作台的代码选区与会话联动，右侧选中 tags.py 中的函数，左侧显示对应文件和行号](../docs/images/editor.png)

## 开启热更新

以下命令从**仓库根目录**运行。按[快速启动](../README.md#快速启动)准备 Python 虚拟环境，并确保 8000 端口没有被桌面窗口占用。

**终端一**　激活虚拟环境后启动后端。

```bash
python -m agent
```

**终端二**　安装依赖并运行开发服务器。

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

访问 [http://localhost:5173](http://localhost:5173)。[Vite 配置](vite.config.ts) 将同源的 `/api` 与 `/ws` 请求代理至本机 8000 端口。如果后端使用其他端口，需要同步修改这两个代理目标。

开发时在 5173 查看热更新。要让 [桌面窗口](../launch.py) 加载新界面，先执行 `npm --prefix frontend run build:check`，再重启窗口。可选的 [Tauri 外壳](src-tauri/tauri.conf.json) 也需要提供生产页面的本地 Python 服务。

## 从界面找到源码

| 界面 | 关键模块 | 改动后重点检查 |
| --- | --- | --- |
| 项目与侧栏 | [App.vue](src/App.vue)、[Sidebar.vue](src/components/Sidebar.vue) | 当前项目、选中会话、草稿和未保存文件保护 |
| 输入框与模型选择 | [Composer.vue](src/components/Composer.vue)、[workbench.ts](src/workbench.ts) | `@` 引用、模式切换、输入法组合键、排队与停止 |
| 流式消息与审批 | [Transcript.vue](src/components/Transcript.vue)、[Markdown.vue](src/components/Markdown.vue) | 重连去重、增量输出、Markdown 清理和审批结果 |
| 文件树与编辑器 | [FileExplorer.vue](src/components/FileExplorer.vue)、[WorkspacePanel.vue](src/components/WorkspacePanel.vue)、[CodeCanvas.vue](src/components/CodeCanvas.vue) | 切换标签、选区行号、磁盘冲突、合并保存 |
| Git 操作 | [GitPanel.vue](src/components/GitPanel.vue) | 暂存区变化、分支切换、独立工作树 |
| 终端 | [TerminalPanel.vue](src/components/TerminalPanel.vue)、[TerminalSession.vue](src/components/TerminalSession.vue) | 多会话、窗口缩放、隐藏和结束进程 |
| 设置与自动化 | [Dialogs.vue](src/components/Dialogs.vue) | 主题、模型配置、定时任务创建和暂停 |

## 三个容易出错的交互

**切换项目时，旧请求刚好返回。** 发起请求时固定当前项目，收到结果时核对项目和请求序号。会话连接使用代次标识，旧 WebSocket 的迟到事件不能覆盖新会话。

**助手和用户同时编辑一个文件。** 加载文件时保留磁盘原文，保存时将原文作为 `original` 一起提交。若磁盘内容改变，保留编辑缓冲，让用户比较后再保存。新建文件传 `null`，以防覆盖同名文件。

**用户隐藏了终端。** 隐藏面板时仍保留会话。关闭终端标签或切换项目才会销毁对应的终端组件。调整宽高后，前端向 `/ws/terminal` 发送行列数，后端同步调整伪终端。

## 快捷键

| 操作 | Windows / Linux | macOS |
| --- | --- | --- |
| 新建会话 | Ctrl N | ⌘ N |
| 搜索会话 | Ctrl K | ⌘ K |
| 展开或收起侧栏 | Ctrl B | ⌘ B |
| 打开项目 | Ctrl O | ⌘ O |
| 显示文件面板 | Ctrl P | ⌘ P |
| 显示或隐藏终端 | Ctrl + 反引号 | ⌘ + 反引号 |
| 保存文件 | Ctrl S | ⌘ S |
| 附加文件或选区 | Ctrl L | ⌘ L |
| 发送或排队 / 换行 | Enter / Shift Enter | Enter / Shift Enter |

浏览器可能会优先处理新建窗口、打开文件等系统快捷键。遇到这种情况，使用界面中的对应按钮。编辑器和终端获得焦点后，优先保留各自的组合键。

## 提交前检查

```bash
npm --prefix frontend run build:check
python tests/browser_smoke.py
```

第一条命令执行类型检查并生成 `frontend/dist`。第二条命令需要 Chrome 和 Python 的 `browser`、`dev` 可选依赖，详见[本地验证](../SUMMARY.md#本地验证)。需要统一代码格式时，运行 `npm --prefix frontend run format`，再核对格式变更范围。

手动回归时，先在窄窗口收起侧栏，再切到深色主题。用同一条任务检查输入框、审批卡片、文件差异和提交按钮是否仍可操作。下图是暂存单个文件后的预期界面。

![深色主题下的会话与 Git 差异面板，变更已暂存，底部显示提交说明和文件数量](../docs/images/git-review.png)
