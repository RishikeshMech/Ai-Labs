from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session
from typing import Optional
from app.database import get_db
from app.services.ai_gateway import validate_ai_gateway_token, ChatCompletionRequest, ai_gateway_client, AiUsagePolicy
from app.schemas.envelope import success_envelope

router = APIRouter(prefix="/internal/ai-gateway", tags=["AI Gateway"])

@router.post("/v1/chat/completions", response_model=dict)
async def chat_completions(request: Request, body: dict, db: Session = Depends(get_db), authorization: Optional[str] = Header(None)):
    # Validate session-scoped bearer token
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.split(" ", 1)[1]
    try:
        payload = validate_ai_gateway_token(token)
        session_id = payload.get("sessionId")
        caps = payload.get("caps", {})
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))

    # Extract model etc from body (OpenAI shaped)
    model = body.get("model", "gpt-4o-mini")
    messages = body.get("messages", [])
    max_tokens = body.get("max_tokens")
    temperature = body.get("temperature")
    # Enforce caps from token
    policy = AiUsagePolicy(
        max_tokens_per_call=caps.get("maxTokensPerCall", 2000),
        max_calls_per_session=caps.get("maxCallsPerSession", 20),
        allowed_models=caps.get("allowedModels", ["gpt-4o-mini"]),
        timeout_ms=30000
    )
    req = ChatCompletionRequest(model=model, messages=messages, max_tokens=max_tokens, temperature=temperature)
    try:
        resp = ai_gateway_client.complete(req, policy, session_id, db)
        # Return OpenAI shaped
        return {
            "id": resp.id,
            "object": resp.object,
            "created": resp.created,
            "model": resp.model,
            "choices": resp.choices,
            "usage": resp.usage
        }
    except ValueError as e:
        # Caps enforcement etc -> 429 or 400?
        msg = str(e)
        if "cap exceeded" in msg or "not allowed" in msg:
            raise HTTPException(status_code=429, detail=msg)
        raise HTTPException(status_code=400, detail=msg)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
