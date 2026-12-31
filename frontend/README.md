# HaoCode 前端

Vue 3、TypeScript 和 Vite。Monaco 与 Xterm 在首次打开对应面板时加载。

在仓库根目录按 [启动说明](../README.md) 安装 Python 依赖，然后在两个终端分别运行后端和开发服务器。

```bash
python -m agent
```

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

访问 [Vite 开发页面](http://localhost:5173)。Vite 将同源的 `/api` 和 `/ws` 代理至本机 8000 端口。使用 `npm --prefix frontend run build:check` 进行类型检查和打包，`npm --prefix frontend run format` 格式化源码。

主界面由 `App.vue` 组织，`workbench.ts` 声明共享类型和项目请求头。会话通过 HTTP 发起任务，WebSocket 订阅执行快照，换页后可恢复。终端使用独立的双向 WebSocket。

日常桌面启动使用根目录下的 `launch.py`。保留的 Tauri 工程为可选外壳，需先启动提供生产前端的本地 Python 服务。
