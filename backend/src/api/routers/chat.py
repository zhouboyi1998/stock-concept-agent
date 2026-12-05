"""Chat 接口：单轮自然语言问答（薄路由）。

- 未配置 LLM Key → 503（前端提示去 backend/.env 配置）；
- Agent 执行异常 → 500（统一捕获，细节写日志，不向前端暴露堆栈）；
- 同步 def 路由：FastAPI 自动放入线程池执行，LLM/工具阻塞不会拖住事件循环。
"""
import logging
import time

from fastapi import APIRouter, HTTPException

from src.agent.contracts import ToolTrace
from src.agent.langgraph_impl.graph import AgentNotConfiguredError, run_agent
from src.api.schemas import ChatIn, ChatOut
from src.config import AGENT_LLM_MODEL, llm_configured

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

_KEY_HINT = (
    "未配置 LLM Key：请在 backend/.env 中设置 AGENT_LLM_API_KEY"
    "（模板见 backend/.env.example），保存后重启后端"
)


@router.post("", response_model=ChatOut, summary="单轮自然语言问答（Plan-and-Execute）")
def chat(payload: ChatIn) -> ChatOut:
    if not llm_configured():
        raise HTTPException(status_code=503, detail=_KEY_HINT)

    started = time.perf_counter()
    try:
        result = run_agent(payload.question)
    except AgentNotConfiguredError as exc:  # 运行期 Key 被清空等竞态
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 对外统一 500，细节进日志
        logger.exception("Agent 执行失败")
        raise HTTPException(status_code=500, detail=f"Agent 执行失败：{exc}") from exc

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    return ChatOut(
        answer=result.get("answer", ""),
        tool_trace=[ToolTrace(**t) for t in result.get("tool_trace", [])],
        data_quality=result.get("data_quality", ""),
        elapsed_ms=elapsed_ms,
        model=AGENT_LLM_MODEL,
    )
