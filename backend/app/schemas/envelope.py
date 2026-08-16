from typing import Any, Optional, Generic, TypeVar
from pydantic import BaseModel
from datetime import datetime
import uuid

T = TypeVar('T')

class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[Any] = None

class ApiEnvelope(BaseModel):
    success: bool
    data: Optional[Any] = None
    error: Optional[ErrorDetail] = None
    timestamp: str
    traceId: str

def success_envelope(data: Any = None):
    return {
        "success": True,
        "data": data,
        "error": None,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "traceId": str(uuid.uuid4())
    }

def error_envelope(code: str, message: str, details: Any = None, status_code: int = 400):
    return {
        "success": False,
        "data": None,
        "error": {"code": code, "message": message, "details": details},
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "traceId": str(uuid.uuid4())
    }
