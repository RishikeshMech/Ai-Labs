from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
import uuid
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class AppException(HTTPException):
    def __init__(self, status_code: int, code: str, message: str, details=None):
        super().__init__(status_code=status_code, detail=message)
        self.code = code
        self.message = message
        self.details = details

# Specific errors
class LabNotFound(AppException):
    def __init__(self, details=None):
        super().__init__(404, "LAB_NOT_FOUND", "Lab not found", details)

class SessionNotFound(AppException):
    def __init__(self, details=None):
        super().__init__(404, "SESSION_NOT_FOUND", "Lab session not found", details)

class SessionExpired(AppException):
    def __init__(self, details=None):
        super().__init__(400, "SESSION_EXPIRED", "Lab session has expired", details)

class SessionAlreadyActive(AppException):
    def __init__(self, details=None):
        super().__init__(409, "SESSION_ALREADY_ACTIVE", "Student already has an active lab session", details)

class SessionAlreadyFinalized(AppException):
    def __init__(self, details=None):
        super().__init__(409, "SESSION_ALREADY_FINALIZED", "Session already finalized (submitted or expired)", details)

class HintLevelLocked(AppException):
    def __init__(self, details=None):
        super().__init__(400, "HINT_LEVEL_LOCKED", "Hint level locked: must request sequentially", details)

class HintRateLimited(AppException):
    def __init__(self, details=None):
        super().__init__(429, "HINT_RATE_LIMITED", "Hint request rate limited: please wait", details)

class RequirementNotFound(AppException):
    def __init__(self, details=None):
        super().__init__(404, "REQUIREMENT_NOT_FOUND", "Requirement not found", details)

class EnvironmentProvisionFailed(AppException):
    def __init__(self, details=None):
        super().__init__(500, "ENVIRONMENT_PROVISION_FAILED", "Failed to provision lab environment", details)

class ValidationFailed(AppException):
    def __init__(self, message="Validation failed", details=None):
        super().__init__(422, "VALIDATION_ERROR", message, details)

class Unauthorized(AppException):
    def __init__(self, details=None):
        super().__init__(401, "UNAUTHORIZED", "Unauthorized", details)

class RateLimited(AppException):
    def __init__(self, details=None):
        super().__init__(429, "RATE_LIMITED", "Rate limited", details)

async def app_exception_handler(request: Request, exc: AppException):
    logger.warning(f"AppException {exc.code}: {exc.message} path={request.url.path}")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "data": None,
            "error": {"code": exc.code, "message": exc.message, "details": exc.details},
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "traceId": str(uuid.uuid4())
        }
    )

async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    code = "UNAUTHORIZED" if exc.status_code == 401 else "FORBIDDEN" if exc.status_code == 403 else "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "data": None,
            "error": {"code": code, "message": exc.detail, "details": None},
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "traceId": str(uuid.uuid4())
        }
    )

async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "data": None,
            "error": {"code": "VALIDATION_ERROR", "message": "Validation failed", "details": exc.errors()},
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "traceId": str(uuid.uuid4())
        }
    )

async def generic_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled exception at {request.url.path}: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "data": None,
            "error": {"code": "INTERNAL_ERROR", "message": "Internal server error", "details": str(exc)},
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "traceId": str(uuid.uuid4())
        }
    )
