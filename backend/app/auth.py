from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Header, HTTPException, status

from .db import connect


@dataclass(frozen=True)
class CurrentUser:
    id: str
    display_name: str
    role: str
    team: str | None


def authenticate(username: str, password: str) -> CurrentUser | None:
    digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
    with connect() as connection:
        row = connection.execute(
            "SELECT id, display_name, role, team, password_hash FROM system_users WHERE username = ? AND is_active = 1",
            (username,),
        ).fetchone()
    if not row or not secrets.compare_digest(row["password_hash"], digest):
        return None
    return CurrentUser(row["id"], row["display_name"], row["role"], row["team"])


def create_session(user_id: str) -> tuple[str, str]:
    token = secrets.token_urlsafe(36)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=12)
    with connect() as connection:
        connection.execute("DELETE FROM auth_sessions WHERE expires_at <= ?", (now.isoformat(),))
        connection.execute(
            "INSERT INTO auth_sessions(token,user_id,expires_at,created_at) VALUES (?, ?, ?, ?)",
            (token, user_id, expires.isoformat(), now.isoformat()),
        )
        connection.commit()
    return token, expires.isoformat()


def current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")
    token = authorization.removeprefix("Bearer ").strip()
    with connect() as connection:
        row = connection.execute(
            """SELECT u.id, u.display_name, u.role, u.team, s.expires_at
               FROM auth_sessions s JOIN system_users u ON u.id = s.user_id
               WHERE s.token = ? AND u.is_active = 1""",
            (token,),
        ).fetchone()
    if not row or datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已过期")
    return CurrentUser(row["id"], row["display_name"], row["role"], row["team"])


def require_role(user: CurrentUser, role: str) -> CurrentUser:
    if user.role != role:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权访问该功能")
    return user
