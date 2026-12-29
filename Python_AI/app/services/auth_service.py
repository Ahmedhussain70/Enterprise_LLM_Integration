from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.config import Settings
from app.infrastructure.database.platform_db import utc_now_iso

if TYPE_CHECKING:
    from app.infrastructure.database.platform_db import PlatformDatabase

_bearer_scheme = HTTPBearer(auto_error=False)
AUTH_COOKIE_NAME = "access_token"


class AuthenticatedUser(BaseModel):
    """Verified user identity backed by the Platform Database."""

    user_id: str
    username: str
    email: str = ""
    role: str
    is_active: bool = True
    permissions: list[str] = []


def hash_password(password: str) -> str:
    """Hash a password using scrypt with a random 16-byte salt."""
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${base64.b64encode(salt).decode('ascii')}${base64.b64encode(derived).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    try:
        scheme, n_str, r_str, p_str, salt_b64, hash_b64 = stored_hash.split("$", 5)
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_str),
            r=int(r_str),
            p=int(p_str),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


class AuthService:
    """Platform authentication & RBAC backed by PlatformDatabase and HS256 JWTs."""

    def __init__(self, settings: Settings, db: PlatformDatabase | None = None) -> None:
        self._settings = settings
        self._db = db

    def _get_signing_secret(self) -> bytes:
        secret = (self._settings.auth_jwt_secret or "").strip()
        if not secret:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication is not configured (AUTH_JWT_SECRET is empty).",
            )
        return secret.encode("utf-8")

    def create_access_token(
        self,
        *,
        user_id: str,
        username: str,
        role: str,
        email: str = "",
        permissions: list[str] | None = None,
        ttl_seconds: int | None = None,
        jti: str | None = None,
    ) -> str:
        """Issue a signed HS256 JWT (never self-assigned by client input)."""
        secret = self._get_signing_secret()
        now = int(time.time())
        exp = now + int(ttl_seconds or self._settings.auth_token_ttl_seconds)
        token_jti = jti or uuid4().hex
        header = {"alg": "HS256", "typ": "JWT"}
        payload = {
            "jti": token_jti,
            "sub": str(user_id),
            "username": username,
            "email": email,
            "role": role,
            "permissions": list(permissions or []),
            "iss": self._settings.auth_jwt_issuer,
            "iat": now,
            "exp": exp,
        }
        h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
        return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"

    def _decode_and_verify_jwt(self, token: str) -> dict[str, Any]:
        if not token or token.count(".") != 2:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        secret = self._get_signing_secret()
        h_b64, p_b64, sig_b64 = token.split(".")
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = hmac.new(secret, signing_input, hashlib.sha256).digest()

        try:
            actual_sig = _b64url_decode(sig_b64)
            header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
            payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Malformed authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

        if header.get("alg") != "HS256" or not hmac.compare_digest(actual_sig, expected_sig):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication signature.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        exp = payload.get("exp")
        if exp is None or int(exp) < int(time.time()):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has expired.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return payload

    def verify_token(self, token: str) -> AuthenticatedUser:
        """Verify JWT signature, session revocation, and live DB user/role status."""
        payload = self._decode_and_verify_jwt(token)
        sub = str(payload.get("sub") or "").strip()
        role = str(payload.get("role") or "").strip().lower()
        username = str(payload.get("username") or sub).strip()
        email = str(payload.get("email") or "").strip()
        jti = str(payload.get("jti") or "").strip()

        if not sub or not role:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token is missing required claims.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if self._db is not None:
            # Check session revocation if this token was issued with a DB session
            if jti:
                sess = self._db.fetch_one(
                    "SELECT revoked_at FROM user_sessions WHERE token_jti = ?",
                    (jti,),
                )
                if sess is not None and sess.get("revoked_at") is not None:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Session has been logged out or revoked.",
                        headers={"WWW-Authenticate": "Bearer"},
                    )

            # Always resolve live role & active status from PlatformDatabase when user exists in DB
            if sub.isdigit():
                user_row = self._db.fetch_one(
                    """
                    SELECT u.id, u.name, u.email, u.is_active, r.name AS role_name
                    FROM users u
                    JOIN roles r ON r.id = u.role_id
                    WHERE u.id = ?
                    """,
                    (int(sub),),
                )
                if not user_row:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="User account not found.",
                        headers={"WWW-Authenticate": "Bearer"},
                    )
                if not user_row["is_active"]:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="User account is inactive.",
                        headers={"WWW-Authenticate": "Bearer"},
                    )
                username = str(user_row["name"])
                email = str(user_row["email"])
                role = str(user_row["role_name"]).lower()

        raw_perms = payload.get("permissions")
        permissions = [str(p) for p in raw_perms] if isinstance(raw_perms, list) else []
        return AuthenticatedUser(
            user_id=sub,
            username=username,
            email=email,
            role=role,
            is_active=True,
            permissions=permissions,
        )

    def authenticate_user(self, email: str, password: str) -> tuple[str, AuthenticatedUser]:
        """Authenticate email + password against PlatformDatabase and issue a session JWT."""
        if self._db is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Platform database is unavailable.",
            )
        normalized_email = (email or "").strip().lower()
        row = self._db.fetch_one(
            """
            SELECT u.id, u.name, u.email, u.password_hash, u.is_active, r.name AS role_name
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE LOWER(u.email) = ?
            """,
            (normalized_email,),
        )
        if not row or not verify_password(password, row["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        if not row["is_active"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is deactivated. Contact an administrator.",
            )

        now_iso = utc_now_iso()
        self._db.execute_update(
            "UPDATE users SET last_login_at = ?, updated_at = ? WHERE id = ?",
            (now_iso, now_iso, row["id"]),
        )

        jti = uuid4().hex
        exp = int(time.time()) + int(self._settings.auth_token_ttl_seconds)
        self._db.execute(
            """
            INSERT INTO user_sessions (token_jti, user_id, expires_at, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (jti, row["id"], exp, now_iso),
        )

        user = AuthenticatedUser(
            user_id=str(row["id"]),
            username=str(row["name"]),
            email=str(row["email"]),
            role=str(row["role_name"]).lower(),
            is_active=True,
        )
        token = self.create_access_token(
            user_id=user.user_id,
            username=user.username,
            email=user.email,
            role=user.role,
            jti=jti,
        )
        return token, user

    def logout(self, token: str | None) -> None:
        """Revoke the session JTI in PlatformDatabase."""
        if not token or self._db is None:
            return
        try:
            payload = self._decode_and_verify_jwt(token)
        except HTTPException:
            return
        jti = str(payload.get("jti") or "").strip()
        if jti:
            self._db.execute_update(
                "UPDATE user_sessions SET revoked_at = ? WHERE token_jti = ? AND revoked_at IS NULL",
                (utc_now_iso(), jti),
            )

    def refresh_token(self, token: str) -> tuple[str, AuthenticatedUser]:
        """Validate current session, revoke old JTI, and issue a fresh token."""
        user = self.verify_token(token)
        payload = self._decode_and_verify_jwt(token)
        old_jti = str(payload.get("jti") or "").strip()
        if self._db is not None and old_jti:
            self._db.execute_update(
                "UPDATE user_sessions SET revoked_at = ? WHERE token_jti = ?",
                (utc_now_iso(), old_jti),
            )
        new_jti = uuid4().hex
        if self._db is not None and user.user_id.isdigit():
            exp = int(time.time()) + int(self._settings.auth_token_ttl_seconds)
            self._db.execute(
                """
                INSERT INTO user_sessions (token_jti, user_id, expires_at, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (new_jti, int(user.user_id), exp, utc_now_iso()),
            )
        new_token = self.create_access_token(
            user_id=user.user_id,
            username=user.username,
            email=user.email,
            role=user.role,
            jti=new_jti,
        )
        return new_token, user

    # ------------------------------------------------------------------
    # Platform User & Role Management (Admin-only / Bootstrap CLI)
    # ------------------------------------------------------------------

    def list_roles(self) -> list[dict[str, Any]]:
        if self._db is None:
            return []
        return self._db.fetch_all("SELECT id, name, description, created_at, updated_at FROM roles ORDER BY id ASC")

    def list_users(self) -> list[dict[str, Any]]:
        if self._db is None:
            return []
        rows = self._db.fetch_all(
            """
            SELECT u.id, u.name, u.email, r.name AS role, u.role_id,
                   u.is_active, u.last_login_at, u.created_at, u.updated_at
            FROM users u
            JOIN roles r ON r.id = u.role_id
            ORDER BY u.id ASC
            """
        )
        return [{**r, "is_active": bool(r["is_active"])} for r in rows]

    def create_user(
        self,
        *,
        name: str,
        email: str,
        password: str,
        role_name: str = "user",
        is_active: bool = True,
    ) -> dict[str, Any]:
        if self._db is None:
            raise HTTPException(status_code=503, detail="Platform database is unavailable.")
        clean_email = (email or "").strip().lower()
        clean_name = (name or "").strip()
        if not clean_email or "@" not in clean_email:
            raise HTTPException(status_code=400, detail="Valid email address is required.")
        if not clean_name:
            raise HTTPException(status_code=400, detail="User name is required.")

        role_row = self._db.fetch_one("SELECT id, name FROM roles WHERE name = ?", (role_name.strip().lower(),))
        if not role_row:
            raise HTTPException(status_code=400, detail=f"Unknown role '{role_name}'.")
        if self._db.fetch_one("SELECT id FROM users WHERE LOWER(email) = ?", (clean_email,)):
            raise HTTPException(status_code=409, detail=f"User with email '{clean_email}' already exists.")

        try:
            pw_hash = hash_password(password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        now_iso = utc_now_iso()
        user_id = self._db.execute(
            """
            INSERT INTO users (name, email, password_hash, role_id, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (clean_name, clean_email, pw_hash, role_row["id"], 1 if is_active else 0, now_iso, now_iso),
        )
        created = self._db.fetch_one(
            """
            SELECT u.id, u.name, u.email, r.name AS role, u.role_id,
                   u.is_active, u.last_login_at, u.created_at, u.updated_at
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE u.id = ?
            """,
            (user_id,),
        )
        assert created is not None
        return {**created, "is_active": bool(created["is_active"])}

    def update_user(
        self,
        user_id: int,
        *,
        name: str | None = None,
        role_name: str | None = None,
        is_active: bool | None = None,
    ) -> dict[str, Any]:
        if self._db is None:
            raise HTTPException(status_code=503, detail="Platform database is unavailable.")
        existing = self._db.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="User not found.")

        role_id = existing["role_id"]
        if role_name is not None:
            role_row = self._db.fetch_one("SELECT id FROM roles WHERE name = ?", (role_name.strip().lower(),))
            if not role_row:
                raise HTTPException(status_code=400, detail=f"Unknown role '{role_name}'.")
            role_id = role_row["id"]

        new_active = existing["is_active"] if is_active is None else (1 if is_active else 0)
        now_iso = utc_now_iso()
        self._db.execute_update(
            "UPDATE users SET name = ?, role_id = ?, is_active = ?, updated_at = ? WHERE id = ?",
            (
                name.strip() if name is not None else existing["name"],
                role_id,
                new_active,
                now_iso,
                user_id,
            ),
        )
        # Revoke active sessions if user was deactivated
        if new_active == 0:
            self._db.execute_update(
                "UPDATE user_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (now_iso, user_id),
            )
        updated = self._db.fetch_one(
            """
            SELECT u.id, u.name, u.email, r.name AS role, u.role_id,
                   u.is_active, u.last_login_at, u.created_at, u.updated_at
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE u.id = ?
            """,
            (user_id,),
        )
        assert updated is not None
        return {**updated, "is_active": bool(updated["is_active"])}


def _get_auth_service(request: Request) -> AuthService:
    return request.app.state.container.auth_service


def _extract_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> str | None:
    if credentials is not None and credentials.scheme.lower() == "bearer" and credentials.credentials:
        return credentials.credentials
    cookie_token = request.cookies.get(AUTH_COOKIE_NAME)
    if cookie_token and cookie_token.strip():
        return cookie_token.strip()
    return None


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    """Require a valid Bearer token or HttpOnly session cookie (401 if missing/invalid)."""
    token = _extract_token(request, credentials)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _get_auth_service(request).verify_token(token)


async def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedUser | None:
    """Return authenticated user if token/cookie is present, otherwise None."""
    token = _extract_token(request, credentials)
    if not token:
        return None
    return _get_auth_service(request).verify_token(token)


async def require_admin(
    user: AuthenticatedUser = Depends(get_current_user),
) -> AuthenticatedUser:
    """Enforce admin role on all management endpoints (401 unauthenticated, 403 non-admin)."""
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator role required.",
        )
    return user
