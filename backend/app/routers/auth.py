from fastapi import APIRouter, Depends, HTTPException

from ..auth import CurrentUser, authenticate, create_session, current_user
from ..schemas import LoginRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(payload: LoginRequest) -> dict:
    user = authenticate(payload.username, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token, expires_at = create_session(user.id)
    return {
        "token": token,
        "expiresAt": expires_at,
        "user": {"id": user.id, "displayName": user.display_name, "role": user.role, "team": user.team},
    }


@router.get("/me")
def me(user: CurrentUser = Depends(current_user)) -> dict:
    return {"id": user.id, "displayName": user.display_name, "role": user.role, "team": user.team}
