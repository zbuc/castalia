"""
Logging endpoints with Server-Sent Events streaming.
"""

import asyncio
import json
from datetime import datetime
from typing import AsyncGenerator
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter()

# Global log queue for broadcasting messages
log_queue: asyncio.Queue = asyncio.Queue()


def emit_log(level: str, message: str):
    """
    Emit a log entry to all connected clients.

    Args:
        level: Log level (info, success, warning, error)
        message: Log message
    """
    log_entry = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "level": level,
        "message": message,
    }

    # Non-blocking put
    try:
        log_queue.put_nowait(log_entry)
    except asyncio.QueueFull:
        # If queue is full, drop oldest messages
        pass


async def log_generator() -> AsyncGenerator[str, None]:
    """Generate Server-Sent Events stream for logs."""
    # Send initial connection message
    yield f"data: {json.dumps({'timestamp': datetime.utcnow().isoformat() + 'Z', 'level': 'info', 'message': 'Connected to log stream'})}\n\n"

    # Keep sending logs as they come in
    while True:
        try:
            # Wait for a log entry with timeout
            log_entry = await asyncio.wait_for(log_queue.get(), timeout=30.0)
            yield f"data: {json.dumps(log_entry)}\n\n"
        except asyncio.TimeoutError:
            # Send keepalive comment every 30 seconds
            yield ": keepalive\n\n"
        except Exception as e:
            print(f"Error in log generator: {e}")
            break


@router.get("/stream")
async def stream_logs():
    """
    Stream logs using Server-Sent Events.

    Returns:
        StreamingResponse with text/event-stream content type
    """
    return StreamingResponse(
        log_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )


@router.post("/emit")
async def emit_log_entry(level: str, message: str):
    """
    Manually emit a log entry (for testing).

    Args:
        level: Log level (info, success, warning, error)
        message: Log message

    Returns:
        Success response
    """
    emit_log(level, message)
    return {"success": True, "message": "Log emitted"}
