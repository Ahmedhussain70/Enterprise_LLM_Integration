from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.core.app_container import get_auth_service, get_audit_service, get_login_rate_limiter
from app.infrastructure.security.ssrf import RateLimiter
from app.services.admin.audit_service import AuditService
from app.services.auth_service import (
    AUTH_COOKIE_NAME,
    AuthenticatedUser,
    AuthService,
    _extract_token,
    get_current_user,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
_bearer_scheme = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


def _set_auth_cookie(response: Response, request: Request, token: str, max_age: int) -> None:
    is_https = request.url.scheme == "https"
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=is_https,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


@router.post("/login")
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth_service: AuthService = Depends(get_auth_service),
    limiter: RateLimiter = Depends(get_login_rate_limiter),
    audit: AuditService = Depends(get_audit_service),
):
    """Authenticate user against PlatformDatabase, issue JWT + HttpOnly cookie."""
    client_ip = request.client.host if request.client else "unknown"
    limiter.check(f"login:{client_ip}:{payload.email.strip().lower()}")

    try:
        token, user = auth_service.authenticate_user(payload.email, payload.password)
    except HTTPException as exc:
        audit.record_audit(
            actor_id=payload.email.strip().lower(),
            actor_role="anonymous",
            action="auth.login_failed",
            resource_type="user_session",
            ip_address=client_ip,
            after={"status_code": exc.status_code},
        )
        raise

    _set_auth_cookie(response, request, token, auth_service._settings.auth_token_ttl_seconds)
    audit.record_audit(
        actor_id=user.user_id,
        actor_role=user.role,
        action="auth.login_success",
        resource_type="user_session",
        ip_address=client_ip,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user.model_dump(),
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    auth_service: AuthService = Depends(get_auth_service),
):
    """Invalidate current session token in PlatformDatabase and clear cookie."""
    token = _extract_token(request, credentials)
    auth_service.logout(token)
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"status": "ok"}


@router.post("/refresh")
async def refresh(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    auth_service: AuthService = Depends(get_auth_service),
):
    """Issue a refreshed token and rotate the session JTI."""
    token = _extract_token(request, credentials)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    new_token, user = auth_service.refresh_token(token)
    _set_auth_cookie(response, request, new_token, auth_service._settings.auth_token_ttl_seconds)
    return {
        "access_token": new_token,
        "token_type": "bearer",
        "user": user.model_dump(),
    }


@router.get("/me", response_model=AuthenticatedUser)
async def get_me(user: AuthenticatedUser = Depends(get_current_user)):
    """Return the server-verified user identity and role from PlatformDatabase."""
    return user
