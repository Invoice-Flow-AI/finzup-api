from fastapi import APIRouter, HTTPException, status, Depends
from fastapi.security import APIKeyHeader
from .models import UserCreate, UserInDB, Token
from .auth import verify_password, get_password_hash, create_access_token, create_refresh_token, verify_token
from .db import get_user, create_user, update_user
from .config import get_settings
import secrets

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def generate_api_key() -> str:
    return f"sk_{secrets.token_urlsafe(32)}"

async def get_current_user(authorization: str = Depends(api_key_header)):
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    payload = verify_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = await get_user(payload.sub)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user

async def get_current_active_user(current_user: dict = Depends(get_current_user)):
    if not current_user.get("is_active"):
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user

@router.post("/register", response_model=Token)
async def register(user_data: UserCreate):
    existing = await get_user(user_data.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    user_dict = user_data.model_dump()
    user_dict["hashed_password"] = get_password_hash(user_dict.pop("password"))
    user_dict["is_active"] = True
    user_dict["is_superuser"] = False
    user_dict.pop("api_key", None)
    user_dict.pop("api_key_created_at", None)
    user_dict.pop("api_key_last_used", None)
    
    user = await create_user(user_dict)
    
    access_token = create_access_token(user["email"])
    refresh_token = create_refresh_token(user["email"])
    
    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer"
    )

@router.post("/login", response_model=Token)
async def login(email: str, password: str):
    user = await get_user(email)
    if not user or not verify_password(password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )
    
    access_token = create_access_token(user["email"])
    refresh_token = create_refresh_token(user["email"])
    
    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer"
    )

@router.post("/generate-api-key")
async def generate_key(current_user: dict = Depends(get_current_active_user)):
    api_key = generate_api_key()
    await update_user(current_user["id"], {
        "api_key": api_key,
        "api_key_created_at": "now()"
    })
    return {"api_key": api_key}

@router.post("/revoke-api-key")
async def revoke_key(current_user: dict = Depends(get_current_active_user)):
    await update_user(current_user["id"], {
        "api_key": None,
        "api_key_created_at": None
    })
    return {"message": "API key revoked"}
