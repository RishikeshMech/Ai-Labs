import time
import uuid
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from app.core.jwt_utils import jwt, jwt_encode, jwt_decode  # compat layer (python-jose / PyJWT) — fixes Windows `pip install jose` SyntaxError
import httpx

from app.core.config import settings
from app.models.session import AiUsageLog
from sqlalchemy.orm import Session
from pydantic import BaseModel

class AiUsagePolicy(BaseModel):
    max_tokens_per_call: int = settings.ai_max_tokens_per_call
    max_calls_per_session: int = settings.ai_max_calls_per_session
    allowed_models: List[str] = settings.allowed_models_list
    timeout_ms: int = settings.ai_timeout_ms

class ChatCompletionRequest(BaseModel):
    model: str
    messages: List[Dict[str, str]]
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    stream: bool = False

class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: List[Dict[str, Any]]
    usage: Dict[str, int]

def generate_ai_gateway_token(session_id: str, expires_at: datetime) -> str:
    payload = {
        "sessionId": session_id,
        "exp": int(expires_at.timestamp()),
        "iat": int(datetime.utcnow().timestamp()),
        "jti": str(uuid.uuid4()),
        "caps": {
            "maxTokensPerCall": settings.ai_max_tokens_per_call,
            "maxCallsPerSession": settings.ai_max_calls_per_session,
            "allowedModels": settings.allowed_models_list
        }
    }
    token = jwt_encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token

def validate_ai_gateway_token(token: str) -> Dict[str, Any]:
    try:
        payload = jwt_decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
        session_id = payload.get("sessionId")
        if not session_id:
            raise ValueError("Token missing sessionId")
        # exp validated by jwt decode
        return payload
    except Exception as e:
        raise ValueError(f"Invalid AI gateway token: {e}")

def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    # Rough pricing: gpt-4o-mini ~ $0.15/1M prompt $0.60/1M completion, gpt-4o ~ $5/15
    # Simplify: $0.002 per 1K tokens avg
    total = prompt_tokens + completion_tokens
    if "gpt-4o-mini" in model:
        return (prompt_tokens * 0.00000015 + completion_tokens * 0.0000006)
    elif "gpt-4o" in model:
        return (prompt_tokens * 0.000005 + completion_tokens * 0.000015)
    else:
        return total * 0.000002

class AiGatewayClient:
    def complete(self, request: ChatCompletionRequest, policy: AiUsagePolicy, session_id: Optional[str], db: Session) -> ChatCompletionResponse:
        # Enforce caps
        if request.model not in policy.allowed_models:
            raise ValueError(f"Model {request.model} not allowed. Allowed: {policy.allowed_models}")
        if request.max_tokens and request.max_tokens > policy.max_tokens_per_call:
            raise ValueError(f"max_tokens {request.max_tokens} exceeds cap {policy.max_tokens_per_call}")

        # Check per-session call count
        if session_id:
            recent_calls = db.query(AiUsageLog).filter(AiUsageLog.session_id == session_id).count()
            if recent_calls >= policy.max_calls_per_session:
                raise ValueError(f"Session AI call cap exceeded ({policy.max_calls_per_session})")

        # If no real key, mock response and log
        if not settings.openai_api_key and not settings.anthropic_api_key:
            prompt_tokens = sum(len(m.get("content","").split()) for m in request.messages)  # rough
            completion_tokens = 50
            total = prompt_tokens + completion_tokens
            cost = estimate_cost(request.model, prompt_tokens, completion_tokens)
            log = AiUsageLog(
                id=str(uuid.uuid4()),
                session_id=session_id,
                provider="mock",
                model=request.model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total,
                cost_estimate_usd=cost,
                success=True
            )
            db.add(log)
            db.commit()
            # Mock response echo
            last_msg = request.messages[-1].get("content","") if request.messages else ""
            mock_content = f"[MOCK AI] Received {len(request.messages)} messages. Last: {last_msg[:100]}... This is a mock response because no OPENAI_API_KEY is set. To get real AI evaluation, configure OPENAI_API_KEY."
            return ChatCompletionResponse(
                id=f"chatcmpl-{uuid.uuid4().hex[:12]}",
                created=int(time.time()),
                model=request.model,
                choices=[{"index":0, "message":{"role":"assistant","content":mock_content}, "finish_reason":"stop"}],
                usage={"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens, "total_tokens": total}
            )

        # Real provider call - OpenAI compatible
        provider_key = settings.openai_api_key or settings.anthropic_api_key
        provider = "openai" if settings.openai_api_key else "anthropic"
        # Build OpenAI request
        try:
            with httpx.Client(timeout=policy.timeout_ms/1000) as client:
                headers = {"Authorization": f"Bearer {provider_key}", "Content-Type": "application/json"}
                # For Anthropic, would need different endpoint; simplify to OpenAI endpoint for now
                url = "https://api.openai.com/v1/chat/completions"
                payload = {
                    "model": request.model,
                    "messages": request.messages,
                    "max_tokens": request.max_tokens or 500,
                    "temperature": request.temperature or 0.7,
                }
                resp = client.post(url, json=payload, headers=headers)
                # Log regardless
                prompt_tokens = 0
                completion_tokens = 0
                total_tokens = 0
                success = resp.status_code == 200
                try:
                    data = resp.json()
                    usage = data.get("usage", {})
                    prompt_tokens = usage.get("prompt_tokens", 0)
                    completion_tokens = usage.get("completion_tokens", 0)
                    total_tokens = usage.get("total_tokens", prompt_tokens+completion_tokens)
                except:
                    data = {"error": resp.text}
                cost = estimate_cost(request.model, prompt_tokens, completion_tokens)
                log = AiUsageLog(
                    id=str(uuid.uuid4()),
                    session_id=session_id,
                    provider=provider,
                    model=request.model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    cost_estimate_usd=cost,
                    success=success,
                    error_message=None if success else str(data.get("error",""))[:500]
                )
                db.add(log)
                db.commit()
                if not success:
                    raise ValueError(f"Provider error: {data}")
                return ChatCompletionResponse(
                    id=data.get("id", f"chatcmpl-{uuid.uuid4().hex[:12]}"),
                    created=data.get("created", int(time.time())),
                    model=data.get("model", request.model),
                    choices=data.get("choices", []),
                    usage=data.get("usage", {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens, "total_tokens": total_tokens})
                )
        except Exception as e:
            # Log failure if not already logged
            try:
                err_log = AiUsageLog(
                    id=str(uuid.uuid4()),
                    session_id=session_id,
                    provider=provider,
                    model=request.model,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    cost_estimate_usd=0,
                    success=False,
                    error_message=str(e)[:500]
                )
                db.add(err_log)
                db.commit()
            except:
                pass
            raise

ai_gateway_client = AiGatewayClient()
