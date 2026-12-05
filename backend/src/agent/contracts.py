"""Agent 层内部契约（S2）：工具结果与调用轨迹。

- ToolResult：所有工具的统一返回结构，含 data_quality 口径标注（防幻觉第二道防线）；
- ToolTrace：状态机记录的单步工具调用轨迹（/api/chat 返回给前端轨迹面板）。

HTTP 层契约（ChatIn / ChatOut）在 src/api/schemas.py 中定义（S2-C）。
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ToolResult(BaseModel):
    """工具统一返回：ok=False 时 data 为 None、error 给出原因。"""

    ok: bool
    tool: str
    args: dict = Field(default_factory=dict)
    data: Any = None
    data_quality: str = ""
    error: str | None = None


class ToolTrace(BaseModel):
    """单步工具调用轨迹（前端折叠面板展示）。"""

    step: int
    tool: str
    args: dict = Field(default_factory=dict)
    ok: bool
    brief: str            # 结果一句话摘要
    elapsed_ms: int = 0
