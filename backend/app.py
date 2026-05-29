"""
围棋AI教学对战系统 - FastAPI 主程序
路由：
  POST /api/users/login          用户登录/创建
  GET  /api/users                列出所有用户
  GET  /api/progress/{username}  获取教学进度
  POST /api/progress/{username}  保存教学进度
  POST /api/teach/stream         AI教学流式响应
  POST /api/ai-move              AI对战落子
  POST /api/game/new             新建本地游戏
  POST /api/game/{game_id}/move  本地游戏落子
  POST /api/game/{game_id}/pass  本地游戏虚手
  GET  /api/game/{game_id}       获取游戏状态
  WS   /ws/room/{room_id}/{pid}  局域网对战 WebSocket
"""

import os
import json
import uuid
import asyncio
from pathlib import Path
from typing import Dict, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from config import STORAGE_DIR
from ai_client import (
    chat_completion,
    chat_completion_stream,
    TEACH_SYSTEM_PROMPT,
    AI_OPPONENT_SYSTEM_PROMPT,
)
from game_logic import GoBoard, GameRoom

app = FastAPI(title="Go AI Coach", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===== 静态文件 =====
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/{page}.html")
async def serve_html(page: str):
    """Serve any .html file from frontend directory."""
    file = FRONTEND_DIR / f"{page}.html"
    if file.exists():
        return FileResponse(str(file))
    raise HTTPException(status_code=404, detail="Page not found")


@app.get("/")
async def root():
    index = FRONTEND_DIR / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return {"message": "Go AI Coach API is running"}


# ===== 内存中的游戏状态 =====
local_games: Dict[str, GoBoard] = {}
lan_rooms: Dict[str, GameRoom] = {}
room_connections: Dict[str, Dict[str, WebSocket]] = {}  # room_id -> {player_id: ws}


# ===========================
# 用户管理
# ===========================

class LoginRequest(BaseModel):
    username: str


@app.post("/api/users/login")
async def login(req: LoginRequest):
    username = req.username.strip()
    if not username or len(username) > 32:
        raise HTTPException(400, "用户名无效")
    user_dir = Path(STORAGE_DIR) / username
    user_dir.mkdir(parents=True, exist_ok=True)
    progress_file = user_dir / "progress.md"
    if not progress_file.exists():
        progress_file.write_text(
            f"# {username} 的围棋学习进度\n\n## 当前关卡\n第1课：围棋基础\n\n## 学习笔记\n\n",
            encoding="utf-8",
        )
    return {"username": username, "is_new": not progress_file.exists()}


@app.get("/api/users")
async def list_users():
    storage = Path(STORAGE_DIR)
    storage.mkdir(parents=True, exist_ok=True)
    users = [d.name for d in storage.iterdir() if d.is_dir()]
    return {"users": sorted(users)}


# ===========================
# 教学进度（Markdown 持久化）
# ===========================

@app.get("/api/progress/{username}")
async def get_progress(username: str):
    progress_file = Path(STORAGE_DIR) / username / "progress.md"
    if not progress_file.exists():
        raise HTTPException(404, "用户不存在")
    content = progress_file.read_text(encoding="utf-8")
    return {"username": username, "content": content}


class SaveProgressRequest(BaseModel):
    content: str


@app.post("/api/progress/{username}")
async def save_progress(username: str, req: SaveProgressRequest):
    user_dir = Path(STORAGE_DIR) / username
    if not user_dir.exists():
        raise HTTPException(404, "用户不存在")
    progress_file = user_dir / "progress.md"
    progress_file.write_text(req.content, encoding="utf-8")
    return {"ok": True}


class AppendNoteRequest(BaseModel):
    note: str


@app.post("/api/progress/{username}/append")
async def append_note(username: str, req: AppendNoteRequest):
    progress_file = Path(STORAGE_DIR) / username / "progress.md"
    if not progress_file.exists():
        raise HTTPException(404, "用户不存在")
    existing = progress_file.read_text(encoding="utf-8")
    updated = existing + f"\n\n---\n{req.note}"
    progress_file.write_text(updated, encoding="utf-8")
    return {"ok": True}


# ===========================
# AI 教学（流式）
# ===========================

class TeachRequest(BaseModel):
    username: str
    messages: list  # [{"role": "user"/"assistant", "content": "..."}]
    lesson_context: Optional[str] = None


@app.post("/api/teach/stream")
async def teach_stream(req: TeachRequest):
    """SSE 流式返回AI教学内容。"""
    system = TEACH_SYSTEM_PROMPT
    if req.lesson_context:
        system += f"\n\n当前学员进度：\n{req.lesson_context}"

    async def event_generator():
        try:
            async for chunk in chat_completion_stream(req.messages, system=system):
                # SSE 格式
                yield f"data: {json.dumps({'delta': chunk}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# ===========================
# AI 对战落子
# ===========================

class AIMoveRequest(BaseModel):
    game_id: str
    board_state: list       # 19x19 二维数组
    move_history: list      # 历史着法描述列表
    difficulty: str = "normal"  # easy / normal / hard


@app.post("/api/ai-move")
async def ai_move(req: AIMoveRequest):
    board_summary = _board_to_text(req.board_state)
    history_text = "、".join(req.move_history[-10:]) if req.move_history else "无"
    game = local_games.get(req.game_id)
    if not game:
        raise HTTPException(404, "游戏不存在")

    user_msg = (
        f"棋盘坐标：列 A-{'S' if game.size==19 else 'M' if game.size==13 else 'I'}（跳过I），"
        f"行 1-{game.size}（从下到上）。例如：A1=左下角。\n\n"
        f"当前局面（●=黑 ○=白 .=空）：\n{board_summary}\n\n"
        f"最近几步：{history_text}\n\n"
        f"你是白棋○。难度：{req.difficulty}。请给出落子坐标。"
    )
    messages = [{"role": "user", "content": user_msg}]

    for attempt in range(3):
        try:
            response = await chat_completion(
                messages, system=AI_OPPONENT_SYSTEM_PROMPT, max_tokens=256, temperature=0.3
            )
            response = response.strip()
            if response.startswith("```"):
                response = response.split("```")[1]
                if response.startswith("json"):
                    response = response[4:]
            result = json.loads(response)
            move_str = result.get("move", "pass")
            reason = result.get("reason", "")

            if move_str.upper() == "PASS":
                game_over = game.pass_turn()
                return {"move": "pass", "reason": reason, "ok": True,
                        "message": "AI虚手", "game_state": game.to_dict(), "game_over": game_over}

            rc = game.coord_to_rc(move_str)
            if not rc:
                messages.append({"role": "user", "content": f"坐标{move_str}无效，请用标准格式如D4、Q16（列A-{'S' if game.size==19 else 'M' if game.size==13 else 'I'}，跳过I）。"})
                continue

            ok, msg, captured = game.place_stone(*rc)
            if ok:
                return {"move": move_str, "reason": reason, "ok": True,
                        "message": msg, "game_state": game.to_dict(), "captured": captured}
            else:
                messages.append({"role": "user", "content": f"落子{move_str}失败：{msg}。请换个位置。"})
                continue
        except (json.JSONDecodeError, KeyError) as e:
            messages.append({"role": "user", "content": f"回复格式错误，请严格输出：{{\"move\":\"D4\",\"reason\":\"原因\"}}"})
            continue
        except Exception:
            break

    # 全部重试失败 → 随机找空位
    import random
    empty = [(r, c) for r in range(game.size) for c in range(game.size) if game.board[r][c] == 0]
    if empty:
        r, c = random.choice(empty)
        game.place_stone(r, c)
        cols = "ABCDEFGHJKLMNOPQRST"
        move_str = f"{cols[c]}{r+1}"
        return {"move": move_str, "reason": "AI随机落子", "ok": True,
                "message": "", "game_state": game.to_dict(), "captured": []}
    else:
        game.pass_turn()
        return {"move": "pass", "reason": "无空位，虚手", "ok": True,
                "message": "AI虚手", "game_state": game.to_dict(), "game_over": True}


# ===========================
# 本地游戏管理
# ===========================

class NewGameRequest(BaseModel):
    size: int = 19
    mode: str = "ai"  # ai / local


@app.post("/api/game/new")
async def new_game(req: NewGameRequest):
    size = req.size if req.size in [9, 13, 19] else 19
    game_id = str(uuid.uuid4())[:8]
    local_games[game_id] = GoBoard(size)
    return {"game_id": game_id, "size": size, "game_state": local_games[game_id].to_dict()}


class MoveRequest(BaseModel):
    row: int
    col: int


@app.post("/api/game/{game_id}/move")
async def make_move(game_id: str, req: MoveRequest):
    game = local_games.get(game_id)
    if not game:
        raise HTTPException(404, "游戏不存在")
    ok, msg, captured = game.place_stone(req.row, req.col)
    return {
        "ok": ok,
        "message": msg,
        "captured": captured,
        "game_state": game.to_dict(),
    }


@app.post("/api/game/{game_id}/pass")
async def pass_move(game_id: str):
    game = local_games.get(game_id)
    if not game:
        raise HTTPException(404, "游戏不存在")
    game_over = game.pass_turn()
    result = None
    if game_over:
        result = game.estimate_score()
    return {"ok": True, "game_over": game_over, "result": result, "game_state": game.to_dict()}


@app.get("/api/game/{game_id}")
async def get_game(game_id: str):
    game = local_games.get(game_id)
    if not game:
        raise HTTPException(404, "游戏不存在")
    return game.to_dict()


@app.post("/api/game/{game_id}/score")
async def get_score(game_id: str):
    game = local_games.get(game_id)
    if not game:
        raise HTTPException(404, "游戏不存在")
    return game.estimate_score()


# ===========================
# 局域网对战 WebSocket
# ===========================

@app.websocket("/ws/room/{room_id}/{player_id}")
async def websocket_room(ws: WebSocket, room_id: str, player_id: str):
    await ws.accept()

    # 获取或创建房间
    if room_id not in lan_rooms:
        lan_rooms[room_id] = GameRoom(room_id)
        room_connections[room_id] = {}

    room = lan_rooms[room_id]
    connections = room_connections[room_id]

    # 尝试加入游戏
    color = room.join(player_id)
    connections[player_id] = ws

    # 通知加入
    await ws.send_json({
        "type": "joined",
        "color": color,
        "player_id": player_id,
        "status": room.status,
        "player_count": len(room.players),
    })

    # 如果两人都在，广播开始
    if room.status == "playing":
        await _broadcast(room_id, {
            "type": "game_start",
            "message": "双方已就位，黑棋先行！",
            "game_state": room.board.to_dict(),
        })

    try:
        while True:
            data = await ws.receive_json()
            msg_type = data.get("type")

            if msg_type == "move":
                if room.status != "playing":
                    await ws.send_json({"type": "error", "message": "游戏未开始"})
                    continue
                # 校验是否轮到该玩家
                player_color = room.players.get(player_id)
                if player_color != room.board.current_player:
                    await ws.send_json({"type": "error", "message": "还没轮到你"})
                    continue

                row, col = data.get("row"), data.get("col")
                ok, msg, captured = room.board.place_stone(row, col)
                if not ok:
                    await ws.send_json({"type": "error", "message": msg})
                else:
                    await _broadcast(room_id, {
                        "type": "move",
                        "row": row,
                        "col": col,
                        "color": player_color,
                        "captured": captured,
                        "message": msg,
                        "game_state": room.board.to_dict(),
                    })

            elif msg_type == "pass":
                player_color = room.players.get(player_id)
                if player_color != room.board.current_player:
                    await ws.send_json({"type": "error", "message": "还没轮到你"})
                    continue
                game_over = room.board.pass_turn()
                payload = {
                    "type": "pass",
                    "color": player_color,
                    "game_state": room.board.to_dict(),
                }
                if game_over:
                    result = room.board.estimate_score()
                    room.status = "finished"
                    room.result = result
                    payload["type"] = "game_over"
                    payload["result"] = result
                await _broadcast(room_id, payload)

            elif msg_type == "resign":
                player_color = room.players.get(player_id)
                winner = "白" if player_color == 1 else "黑"
                room.status = "finished"
                await _broadcast(room_id, {
                    "type": "game_over",
                    "result": {"winner": winner, "reason": "认输"},
                    "game_state": room.board.to_dict(),
                })

            elif msg_type == "chat":
                await _broadcast(room_id, {
                    "type": "chat",
                    "player_id": player_id,
                    "message": data.get("message", ""),
                })

    except WebSocketDisconnect:
        room.leave(player_id)
        connections.pop(player_id, None)
        await _broadcast(room_id, {
            "type": "player_left",
            "player_id": player_id,
            "message": f"玩家 {player_id} 已离开",
        })
        # 清理空房间
        if not room.players:
            lan_rooms.pop(room_id, None)
            room_connections.pop(room_id, None)


async def _broadcast(room_id: str, message: dict):
    connections = room_connections.get(room_id, {})
    dead = []
    for pid, ws in connections.items():
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(pid)
    for pid in dead:
        connections.pop(pid, None)


# ===========================
# 工具函数
# ===========================

def _board_to_text(board: list) -> str:
    """将棋盘二维数组转为紧凑文本表示（供AI理解）。"""
    cols = "ABCDEFGHJKLMNOPQRST"
    size = len(board)
    lines = []
    for r in range(size - 1, -1, -1):
        row_str = f"{r+1:2d} " + " ".join(
            "." if board[r][c] == 0 else ("●" if board[r][c] == 1 else "○")
            for c in range(size)
        )
        lines.append(row_str)
    col_header = "   " + " ".join(cols[:size])
    return col_header + "\n" + "\n".join(lines)


# ===========================
# 启动入口
# ===========================

if __name__ == "__main__":
    import uvicorn
    from config import HOST, PORT

    Path(STORAGE_DIR).mkdir(parents=True, exist_ok=True)
    print(f"🎯 围棋AI教学系统启动中...")
    print(f"📦 后端地址: http://{HOST}:{PORT}")
    print(f"📂 数据目录: {STORAGE_DIR}")
    uvicorn.run("app:app", host=HOST, port=PORT, reload=True)
