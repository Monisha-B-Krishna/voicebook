import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash

# Load the root .env file explicitly.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))

OWNER_USERNAME = os.getenv("OWNER_USERNAME", "")
OWNER_PASSWORD_HASH = os.getenv("OWNER_PASSWORD_HASH", "")

password_hash = PasswordHash.recommended()
bearer_scheme = HTTPBearer(auto_error=False)


def verify_owner_password(username: str, password: str) -> bool:
    if not OWNER_USERNAME or not OWNER_PASSWORD_HASH:
        return False

    if username != OWNER_USERNAME:
        return False

    return password_hash.verify(password, OWNER_PASSWORD_HASH)


def create_access_token(username: str) -> str:
    if not JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")

    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=JWT_EXPIRE_MINUTES
    )

    payload = {
        "sub": username,
        "role": "owner",
        "exp": expires_at,
    }

    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def get_current_owner(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
):
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Owner authentication required.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not credentials or not JWT_SECRET_KEY:
        raise unauthorized

    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
        )

        username = payload.get("sub")
        role = payload.get("role")

        if (
            username != OWNER_USERNAME
            or role != "owner"
            or not OWNER_USERNAME
        ):
            raise unauthorized

        return {"username": username, "role": role}

    except jwt.InvalidTokenError:
        raise unauthorized

