from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.core.security import (
    verify_owner_password,
    create_access_token,
    JWT_EXPIRE_MINUTES,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
def owner_login(credentials: LoginRequest):
    if not verify_owner_password(
        credentials.username,
        credentials.password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    token = create_access_token(credentials.username)

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": JWT_EXPIRE_MINUTES * 60,
        "role": "owner",
    }
