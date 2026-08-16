"""
JWT compatibility layer for AI Labs.

On Windows, users sometimes `pip install jose` (the old Py2-only package at https://pypi.org/project/jose/)
instead of `python-jose`. The old package has `print` without parentheses and crashes on Python3:

  File ".../site-packages/jose.py", line 546
    print decrypt(deserialize_compact(jwt), {'k':key},
          ^
  SyntaxError: Missing parentheses in call to 'print'.

This module tries, in order:
  1) python-jose  (`from jose import jwt`) — the intended dep (`python-jose[cryptography]==3.5.0`)
  2) PyJWT        (`import jwt`)           — modern, pure, no cryptography extras, always works on Python3

It exposes `jwt_encode`, `jwt_decode`, and `JWTError` with a stable API so the rest of the codebase
doesn't need to know which library is present. If the user accidentally installed the broken `jose`
package, we ignore it and fall back to PyJWT automatically.

Also see: backend/requirements.txt — we now depend on BOTH `python-jose[cryptography]` and `PyJWT`
so at least one is always available.
"""
from typing import Dict, Any

# Try python-jose first (preferred, has cryptography backend)
_jose_available = False
_pyjwt_available = False

try:
    # This will raise SyntaxError if the old `jose` (Py2) is installed, or ImportError if not installed
    from jose import jwt as _jose_jwt  # type: ignore
    from jose.exceptions import JWTError as _JoseJWTError  # type: ignore
    # Validate it's actually python-jose (has `decode` with correct signature and doesn't have broken print)
    if hasattr(_jose_jwt, "decode") and hasattr(_jose_jwt, "encode"):
        jwt = _jose_jwt
        JWTError = _JoseJWTError
        _jose_available = True
    else:
        raise ImportError("jose package missing expected API, fallback to PyJWT")
except (ImportError, SyntaxError, Exception) as e:
    # Fallback to PyJWT (https://pypi.org/project/PyJWT/)
    try:
        import jwt as _pyjwt  # type: ignore

        # PyJWT's exceptions are different
        try:
            from jwt import InvalidTokenError as _PyJWTError  # type: ignore
        except Exception:
            _PyJWTError = Exception  # fallback

        jwt = _pyjwt  # type: ignore
        JWTError = _PyJWTError  # type: ignore
        _pyjwt_available = True
    except ImportError as e2:
        raise ImportError(
            "Neither `python-jose` nor `PyJWT` is installed. "
            "Run: pip uninstall jose -y; pip install \"python-jose[cryptography]==3.5.0\" PyJWT==2.8.0"
        ) from e2

# Public helpers with python-jose-compatible signatures

def jwt_encode(payload: Dict[str, Any], key: str, algorithm: str = "HS256") -> str:
    """
    Encode payload to JWT. Works with both python-jose and PyJWT.
    python-jose: jwt.encode(claims, key, algorithm=alg)
    PyJWT:       jwt.encode(payload, key, algorithm=alg)
    """
    # PyJWT returns str, python-jose also returns str
    return jwt.encode(payload, key, algorithm=algorithm)  # type: ignore

def jwt_decode(token: str, key: str, algorithms=None) -> Dict[str, Any]:
    """
    Decode JWT. Normalizes differences between libraries.
    """
    if algorithms is None:
        algorithms = ["HS256"]
    # Both libs accept `algorithms` list; python-jose requires it named `algorithms`,
    # PyJWT also accepts `algorithms`.
    return jwt.decode(token, key, algorithms=algorithms)  # type: ignore

__all__ = ["jwt", "JWTError", "jwt_encode", "jwt_decode"]
