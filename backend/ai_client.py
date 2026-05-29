"""
封装腾讯 Copilot API 调用，支持普通请求与流式响应（stream=True）。
"""
import json
import httpx
from typing import AsyncGenerator, List, Dict, Any
from config import API_KEY, API_URL, MODEL_NAME


HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}


async def chat_completion(
    messages: List[Dict[str, str]],
    system: str = None,
    max_tokens: int = 2048,
    temperature: float = 0.7,
) -> str:
    """非流式调用（API 仅支持流式，此处收集全部 chunk 后返回完整字符串）。"""
    full = []
    async for chunk in chat_completion_stream(messages, system, max_tokens, temperature):
        full.append(chunk)
    return "".join(full)


async def chat_completion_stream(
    messages: List[Dict[str, str]],
    system: str = None,
    max_tokens: int = 2048,
    temperature: float = 0.7,
) -> AsyncGenerator[str, None]:
    """
    流式调用，逐块 yield 文本 delta。
    调用方使用 `async for chunk in chat_completion_stream(...):` 获取增量内容。
    """
    payload = _build_payload(messages, system, max_tokens, temperature, stream=True)
    async with httpx.AsyncClient(timeout=120) as client:
        async with client.stream("POST", API_URL, headers=HEADERS, json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    data = json.loads(data_str)
                    delta = data["choices"][0].get("delta", {})
                    content = delta.get("content", "")
                    if content:
                        yield content
                except (json.JSONDecodeError, KeyError):
                    continue


def _build_payload(
    messages: List[Dict[str, str]],
    system: str,
    max_tokens: int,
    temperature: float,
    stream: bool,
) -> Dict[str, Any]:
    full_messages = []
    if system:
        full_messages.append({"role": "system", "content": system})
    full_messages.extend(messages)
    return {
        "model": MODEL_NAME,
        "messages": full_messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": stream,
    }


# ===== 预设系统提示 =====
TEACH_SYSTEM_PROMPT = """你是一位专业的围棋教练，名叫"棋道先生"。
你擅长用简洁易懂的中文教授围棋，从最基础的规则开始循序渐进。
每次教学要包含：
1. 概念讲解（简明扼要）
2. 具体示例或练习建议
3. 关键要点总结（用 Markdown 格式）
请用 Markdown 格式输出，便于前端渲染。"""

AI_OPPONENT_SYSTEM_PROMPT = """你是一位围棋AI对手。当前局面会以棋盘坐标数组形式提供。
规则说明：
- 棋盘坐标从 A1（左下）到 S19（右上），字母表示列，数字表示行
- 黑棋先行
- 你需要分析局面，给出最优落子点

请严格按以下 JSON 格式回复（不要有多余内容）：
{"move": "D4", "reason": "占据星位，布局稳健"}

如果局面需要 pass（无好点可下），回复：
{"move": "pass", "reason": "当前局面以pass为宜"}"""
