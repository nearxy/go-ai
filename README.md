# 棋道 · AI围棋教学与对战系统

> 本地全栈 Web 应用：AI教学 + AI对战 + 局域网双人对弈

---

## 项目结构

```
go-ai-coach/
├── backend/
│   ├── app.py           # FastAPI 主程序（含所有路由 + WebSocket）
│   ├── config.py        # API_KEY / URL / 路径配置
│   ├── ai_client.py     # 腾讯 Copilot API 封装（支持流式）
│   ├── game_logic.py    # 围棋规则（落子/提子/打劫/数目）
│   ├── requirements.txt
│   └── storage/
│       └── users/       # 每用户 progress.md 自动创建
├── frontend/
│   ├── index.html       # 主页（用户管理 + 模式选择）
│   ├── board.js         # Canvas 棋盘渲染引擎
│   ├── ai_teach.html    # AI 教学模式
│   ├── ai_match.html    # AI 对战模式
│   └── lan_match.html   # 局域网双人对战
└── README.md
```

---

## 快速启动

### 1. 配置 API Key

编辑 `backend/config.py`，填入你的腾讯 Copilot API Key：

```python
API_KEY = "your_actual_api_key_here"
```

或设置环境变量（推荐）：

```bash
export GO_AI_API_KEY="your_actual_api_key_here"
```

### 2. 安装依赖并启动后端

```bash
cd go-ai-coach/backend
pip install -r requirements.txt
python app.py
```

后端默认监听 `http://0.0.0.0:8000`，局域网内其他设备也可访问。

### 3. 打开前端

直接用浏览器打开 `frontend/index.html`，或通过后端访问：

```
http://localhost:8000/
```

---

## 功能说明

### 主页 `index.html`
- 创建或选择棋手用户（数据存储在 `storage/users/{name}/`）
- 显示学习进度（第几课）
- 跳转三种模式

### AI 教学模式 `ai_teach.html`
- 12课循序渐进：从围棋起源到官子计算
- **流式 SSE**：AI 逐字输出，Markdown 实时渲染
- 左栏课程列表 + 右栏学习笔记（持久化为 `.md` 文件）
- 支持追加笔记、保存进度、上下文记忆（最近10轮对话）
- 快捷提问按钮

### AI 对战模式 `ai_match.html`
- 支持 9/13/19 路棋盘
- 三种 AI 难度（简单/普通/困难）
- 调用大模型作为围棋AI，返回落子坐标 + 分析原因
- 完整围棋规则：提子、打劫、虚手、认输
- 实时提子计数、形势估算（数目法）

### 局域网对战 `lan_match.html`
- 基于 **WebSocket** 的实时双人对弈
- 相同局域网内：两台设备输入相同房间号即可联机
- 先加入者执黑棋，支持聊天、虚手、认输
- 断线检测 + 对局结果弹窗

---

## API 接口概览

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/users/login` | 登录/创建用户 |
| GET | `/api/users` | 获取用户列表 |
| GET | `/api/progress/{user}` | 读取进度 Markdown |
| POST | `/api/progress/{user}` | 保存进度 |
| POST | `/api/progress/{user}/append` | 追加笔记 |
| POST | `/api/teach/stream` | AI教学流式 SSE |
| POST | `/api/ai-move` | AI计算落子 |
| POST | `/api/game/new` | 新建游戏 |
| POST | `/api/game/{id}/move` | 落子 |
| POST | `/api/game/{id}/pass` | 虚手 |
| POST | `/api/game/{id}/score` | 估算形势 |
| WS | `/ws/room/{room}/{pid}` | 局域网对战 WebSocket |

---

## 技术说明

- **前端**：原生 HTML5 + Tailwind CDN + 自绘 Canvas 棋盘（无 WGo.js 依赖）
- **后端**：FastAPI + httpx 异步 HTTP + WebSocket
- **AI接口**：腾讯 Copilot `https://copilot.tencent.com/v2/chat/completions`，支持 `stream=True`
- **数据持久化**：Markdown 文件，路径 `storage/users/{username}/progress.md`
- **局域网通信**：FastAPI WebSocket，每房间独立连接管理

---

## 注意事项

1. 前端直接访问 `http://localhost:8000` 时，需确保后端已启动
2. 局域网对战时，两台设备都应填写 `http://[服务器IP]:8000` 而非 localhost
3. AI对战依赖大模型 API，需保证网络可访问腾讯 Copilot 接口
4. 游戏状态存储在内存中，重启后端后需重新开局
