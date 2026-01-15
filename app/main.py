import time
import hmac
import hashlib
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, Request, Response, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field, field_validator
import uvicorn

from config import settings
from storage import Database
from logging_utils import setup_logger, log_request
from metrics import metrics_registry, increment_counter, observe_latency

logger = setup_logger()


class WebhookMessage(BaseModel):
    message_id: str = Field(..., min_length=1)
    from_: str = Field(..., alias="from")
    to: str
    ts: str
    text: Optional[str] = Field(None, max_length=4096)

    @field_validator("from_", "to")
    @classmethod
    def validate_e164(cls, v: str) -> str:
        if not v.startswith("+") or not v[1:].isdigit():
            raise ValueError("must be in E.164 format (+ followed by digits)")
        return v

    @field_validator("ts")
    @classmethod
    def validate_iso8601(cls, v: str) -> str:
        if not v.endswith("Z"):
            raise ValueError("timestamp must end with Z")
        try:
            datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("invalid ISO-8601 format")
        return v


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    if not settings.WEBHOOK_SECRET:
        logger.error("WEBHOOK_SECRET not set, failing startup")
        raise RuntimeError("WEBHOOK_SECRET must be set")
    
    db.init_db()
    logger.info("Application started successfully")
    yield
    # Shutdown
    logger.info("Application shutting down")


app = FastAPI(lifespan=lifespan)
db = Database()


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    request.state.start_time = time.time()
    
    response = await call_next(request)
    
    latency_ms = (time.time() - request.state.start_time) * 1000
    
    # Increment request counter
    increment_counter(
        "http_requests_total",
        {"path": request.url.path, "status": str(response.status_code)}
    )
    
    # Observe latency
    observe_latency("request_latency_ms", latency_ms)
    
    # Log the request
    log_data = {
        "ts": datetime.utcnow().isoformat() + "Z",
        "level": "INFO",
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "latency_ms": round(latency_ms, 2)
    }
    
    # Add webhook-specific fields if available
    if hasattr(request.state, "webhook_data"):
        log_data.update(request.state.webhook_data)
    
    logger.info("request", extra=log_data)
    
    return response


def verify_signature(body: bytes, signature: str) -> bool:
    expected = hmac.new(
        settings.WEBHOOK_SECRET.encode(),
        body,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


@app.post("/webhook")
async def webhook(request: Request):
    body = await request.body()
    signature = request.headers.get("X-Signature", "")
    
    if not verify_signature(body, signature):
        request.state.webhook_data = {
            "result": "invalid_signature",
            "dup": False
        }
        increment_counter("webhook_requests_total", {"result": "invalid_signature"})
        logger.error("Invalid signature received")
        raise HTTPException(status_code=401, detail="invalid signature")
    
    try:
        message = WebhookMessage.model_validate_json(body)
    except Exception as e:
        request.state.webhook_data = {
            "result": "validation_error",
            "dup": False
        }
        increment_counter("webhook_requests_total", {"result": "validation_error"})
        raise HTTPException(status_code=422, detail=str(e))
    
    is_duplicate = db.insert_message(
        message_id=message.message_id,
        from_msisdn=message.from_,
        to_msisdn=message.to,
        ts=message.ts,
        text=message.text
    )
    
    result = "duplicate" if is_duplicate else "created"
    request.state.webhook_data = {
        "message_id": message.message_id,
        "result": result,
        "dup": is_duplicate
    }
    
    increment_counter("webhook_requests_total", {"result": result})
    
    return {"status": "ok"}


@app.get("/messages")
async def get_messages(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    from_: Optional[str] = Query(None, alias="from"),
    since: Optional[str] = Query(None),
    q: Optional[str] = Query(None)
):
    data, total = db.get_messages(
        limit=limit,
        offset=offset,
        from_msisdn=from_,
        since=since,
        search_text=q
    )
    
    return {
        "data": data,
        "total": total,
        "limit": limit,
        "offset": offset
    }


@app.get("/stats")
async def get_stats():
    return db.get_stats()


@app.get("/health/live")
async def health_live():
    return {"status": "ok"}


@app.get("/health/ready")
async def health_ready():
    if not settings.WEBHOOK_SECRET:
        raise HTTPException(status_code=503, detail="WEBHOOK_SECRET not set")
    
    if not db.check_health():
        raise HTTPException(status_code=503, detail="Database not ready")
    
    return {"status": "ready"}


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics():
    return metrics_registry.generate_metrics()


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
