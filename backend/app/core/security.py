from fastapi import Depends, HTTPException, Header, Request
from typing import Optional
from app.core.jwt_utils import jwt, JWTError, jwt_decode  # compat: python-jose or PyJWT, avoids old `jose` SyntaxError on Windows
from app.core.config import settings
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
import uuid

# Minimal JWT handling: LMS issues JWT with sub (userId) and role claim.
# For MVP we support three header strategies:
# 1) Authorization: Bearer <jwt>
# 2) X-User-Id + X-User-Role (for testing/mock)
# 3) Fallback demo user

DEMO_STUDENT_ID = "00000000-0000-0000-0000-000000000001"
DEMO_INSTRUCTOR_ID = "00000000-0000-0000-0000-000000000002"
DEMO_ADMIN_ID = "00000000-0000-0000-0000-000000000003"

def ensure_demo_users(db: Session):
    for uid, email, name, role in [
        (DEMO_STUDENT_ID, "student@ailabs.local", "Demo Student", "STUDENT"),
        (DEMO_INSTRUCTOR_ID, "instructor@ailabs.local", "Demo Instructor", "INSTRUCTOR"),
        (DEMO_ADMIN_ID, "admin@ailabs.local", "Demo Admin", "ADMIN"),
    ]:
        existing = db.query(User).filter(User.id == uid).first()
        if not existing:
            db.add(User(id=uid, email=email, name=name, role=role))
    db.commit()

def decode_token(token: str):
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
        return payload
    except JWTError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {str(e)}")

def get_current_user(request: Request, db: Session = Depends(get_db),
                     authorization: Optional[str] = Header(None),
                     x_user_id: Optional[str] = Header(None),
                     x_user_role: Optional[str] = Header(None)):
    ensure_demo_users(db)
    # Priority 1: Authorization Bearer
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1]
        # Try as internal AI gateway token first: contains sessionId
        # Fallback to LMS JWT
        try:
            payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
            user_id = payload.get("sub") or payload.get("userId") or payload.get("sessionId")
            # If token is AI gateway token, it has sessionId - treat as system
            if "sessionId" in payload and "sub" not in payload:
                # AI gateway token: create system user context with sessionId
                # For now, return demo student for simplicity; actual gateway validates separately
                user = db.query(User).filter(User.id == DEMO_STUDENT_ID).first()
                return user
            role = payload.get("role") or payload.get("userRole") or "STUDENT"
            # Lookup user or create synthetic
            user = db.query(User).filter(User.id == str(user_id)).first()
            if user:
                return user
            # synthetic user from token
            return User(id=str(user_id), email=f"{user_id}@token.local", name="Token User", role=role)
        except JWTError:
            raise HTTPException(status_code=401, detail="Invalid authentication token")

    # Priority 2: X-User headers
    if x_user_id:
        role = (x_user_role or "STUDENT").upper()
        user = db.query(User).filter(User.id == x_user_id).first()
        if user:
            return user
        # create ephemeral and persist so FK constraints hold (especially on Postgres)
        email = f"{x_user_id}@header.local"
        # Persist synthetic user for FK integrity
        try:
            new_user = User(id=x_user_id, email=email, name="Header User", role=role)
            db.add(new_user)
            db.commit()
            return new_user
        except Exception:
            db.rollback()
            return User(id=x_user_id, email=email, name="Header User", role=role)

    # Priority 3: fallback to demo student (for mock mode convenience)
    user = db.query(User).filter(User.id == DEMO_STUDENT_ID).first()
    return user

def require_role(allowed_roles):
    def checker(current_user: User = Depends(get_current_user)):
        if current_user.role not in allowed_roles:
            raise HTTPException(status_code=403, detail=f"Forbidden: requires {allowed_roles}")
        return current_user
    return checker

# Specific role dependencies
def get_current_student(user: User = Depends(require_role(["STUDENT", "INSTRUCTOR", "ADMIN"]))):
    return user

def get_instructor(user: User = Depends(require_role(["INSTRUCTOR", "ADMIN"]))):
    return user

def get_admin(user: User = Depends(require_role(["ADMIN"]))):
    return user
