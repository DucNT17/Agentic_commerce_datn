"""Live activity & tool telemetry emitter for LangGraph custom streaming.

Allows any agent node or tool invocation to stream structured progress steps
(agent stage, tool name, status, detail) to the frontend in real time via
LangGraph's ``stream_mode="custom"`` without coupling agents to FastAPI/SSE.
"""

from typing import Literal, Optional

from loguru import logger

ActivityStatus = Literal["running", "done", "error"]
ActivityKind = Literal["agent", "tool"]


def emit_activity(
    step_id: str,
    label: str,
    status: ActivityStatus = "running",
    kind: ActivityKind = "agent",
    tool: Optional[str] = None,
    detail: Optional[str] = None,
) -> None:
    """Emit a live activity event if running inside a LangGraph stream."""
    payload = {
        "id": step_id,
        "label": label,
        "status": status,
        "kind": kind,
        "tool": tool,
        "detail": detail,
    }
    try:
        from langgraph.config import get_stream_writer

        writer = get_stream_writer()
        if writer is not None:
            writer(payload)
    except Exception as exc:  # noqa: BLE001 - safe no-op outside LangGraph streaming
        logger.debug("Activity stream writer unavailable: {}", exc)
