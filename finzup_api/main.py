from fastapi import FastAPI, HTTPException, status, UploadFile, File, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from .config import get_settings
from .models import InvoiceData, UserBase, UserCreate, UserUpdate, Token, TokenPayload
from pydantic import BaseModel
from .db import create_audit_log, get_audit_logs, update_user, supabase, get_user, create_user
from .services import process_invoice, get_num_pages, ProcessInvoiceResponse
from .auth import verify_password, get_password_hash, create_access_token, create_refresh_token, verify_token
from .db_init import initialize_database
import os
import uuid
import logging
from datetime import datetime, UTC
from typing import Optional, List, Dict, Any

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

settings = get_settings()
app = FastAPI(title=settings.PROJECT_NAME)
security = HTTPBearer()

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database initialization on startup
@app.on_event("startup")
async def startup_event():
    """Initialize database schema on application startup."""
    logger.info("Starting application...")
    logger.info("Initializing database...")
    
    db_ready = initialize_database()
    
    if not db_ready:
        logger.error("⚠ Database initialization failed. The application may not work correctly.")
        logger.error("Please ensure DATABASE_URL is set and the database is accessible.")
        logger.error("You can run migrations manually with: python run_migration.py")
    else:
        logger.info("✓ Application started successfully")

# Helper function to get current user from token (optional for now)
async def get_current_user_optional(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Optional[Dict[str, Any]]:
    try:
        if not credentials:
            return None
        token = credentials.credentials
        payload = verify_token(token)
        if not payload:
            return None
        # Get user from database
        user = supabase.table("users").select("*").eq("id", payload.sub).execute()
        return user.data[0] if user.data else None
    except:
        return None

# ========== INVOICE PROCESSING ==========
@app.post(f"{settings.API_V1_STR}/process-invoice", response_model=InvoiceData)
async def process_invoice_endpoint(
    file: UploadFile = File(...)
):
    # Validate file type
    file_type = file.filename.split(".")[-1].lower()
    if file_type not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type not allowed. Allowed types: {settings.ALLOWED_EXTENSIONS}"
        )
    
    # Read file content
    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Maximum size: {settings.MAX_UPLOAD_SIZE} bytes"
        )
    
    # Process invoice
    result = await process_invoice(
        content,
        file_type,
        file.filename,
        len(content)
    )
    
    # Create audit log (user_id and api_key are omitted)
    await create_audit_log({
        "user_id": None,
        "api_key": None,
        "file_name": file.filename,
        "file_size": len(content),
        "num_pages": get_num_pages(content, file_type),
        "tokens_used": result.usage_metadata.get("total_tokens", -1),
        "status": "success" if result.invoice_data else "error",
        "created_at": datetime.now(UTC).isoformat(),
        "input_data": {"file_name": file.filename, "file_size": len(content)},
        "output_data": result.invoice_data.model_dump() if result.invoice_data else None,
        "error_message": result.error
    })
    
    if result.error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.error
        )
    
    return result.invoice_data

# ========== AUDIT LOGS ==========
@app.get(f"{settings.API_V1_STR}/audit-logs")
async def get_user_audit_logs(
    limit: int = 100
):
    logs = await get_audit_logs(None, limit)
    return logs

# ========== INVOICES CRUD ==========
@app.get(f"{settings.API_V1_STR}/invoices")
async def get_invoices(
    limit: int = 100,
    offset: int = 0,
    sort_by: str = "-created_date"
):
    """Get all invoices with pagination and sorting"""
    try:
        query = supabase.table("invoices").select("*")
        
        # Apply sorting
        if sort_by.startswith("-"):
            field = sort_by[1:]
            query = query.order(field, desc=True)
        else:
            query = query.order(sort_by, desc=False)
        
        # Apply pagination
        query = query.range(offset, offset + limit - 1)
        
        response = query.execute()
        return response.data
    except Exception as e:
        error_msg = str(e)
        # If table doesn't exist, return empty array
        if "Could not find the table" in error_msg or "PGRST205" in error_msg:
            return []
        raise HTTPException(status_code=500, detail=error_msg)

@app.get(f"{settings.API_V1_STR}/invoices/{{invoice_id}}")
async def get_invoice(invoice_id: str):
    """Get a single invoice by ID"""
    try:
        response = supabase.table("invoices").select("*").eq("id", invoice_id).execute()
        if not response.data:
            raise HTTPException(status_code=404, detail="Invoice not found")
        return response.data[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post(f"{settings.API_V1_STR}/invoices")
async def create_invoice(invoice_data: Dict[str, Any]):
    """Create a new invoice"""
    try:
        invoice_data["id"] = invoice_data.get("id") or str(uuid.uuid4())
        invoice_data["created_date"] = invoice_data.get("created_date") or datetime.now(UTC).isoformat()
        invoice_data["updated_date"] = datetime.now(UTC).isoformat()
        
        # Ensure line_items is JSONB compatible
        if "line_items" in invoice_data and isinstance(invoice_data["line_items"], list):
            # Already a list, Supabase will handle it
            pass
        
        # Ensure custom_fields is JSONB compatible
        if "custom_fields" in invoice_data and isinstance(invoice_data["custom_fields"], dict):
            # Already a dict, Supabase will handle it
            pass
        
        response = supabase.table("invoices").insert(invoice_data).execute()
        return response.data[0] if response.data else invoice_data
    except Exception as e:
        error_msg = str(e)
        if "Could not find the table" in error_msg or "PGRST205" in error_msg:
            raise HTTPException(
                status_code=500,
                detail="Invoices table does not exist. Please run the database migration script to create the required tables."
            )
        raise HTTPException(status_code=500, detail=error_msg)

@app.put(f"{settings.API_V1_STR}/invoices/{{invoice_id}}")
async def update_invoice(invoice_id: str, invoice_data: Dict[str, Any]):
    """Update an existing invoice"""
    try:
        invoice_data["updated_date"] = datetime.now(UTC).isoformat()
        response = supabase.table("invoices").update(invoice_data).eq("id", invoice_id).execute()
        if not response.data:
            raise HTTPException(status_code=404, detail="Invoice not found")
        return response.data[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete(f"{settings.API_V1_STR}/invoices/{{invoice_id}}")
async def delete_invoice(invoice_id: str):
    """Delete an invoice"""
    try:
        response = supabase.table("invoices").delete().eq("id", invoice_id).execute()
        return {"success": True, "message": "Invoice deleted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ========== USERS CRUD ==========
@app.get(f"{settings.API_V1_STR}/users")
async def get_users(limit: int = 100):
    """Get all users"""
    try:
        response = supabase.table("users").select("*").limit(limit).execute()
        return response.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get(f"{settings.API_V1_STR}/users/me")
async def get_current_user(current_user: Optional[Dict[str, Any]] = Depends(get_current_user_optional)):
    """Get current authenticated user"""
    if not current_user:
        # Return a default user for development
        return {
            "id": "user_1",
            "email": "local@example.com",
            "full_name": "Local User",
            "is_active": True,
            "is_superuser": False
        }
    return current_user

@app.post(f"{settings.API_V1_STR}/users")
async def create_user_endpoint(user: UserCreate):
    """Create a new user"""
    try:
        # Check if user already exists
        existing = await get_user(user.email)
        if existing:
            raise HTTPException(status_code=400, detail="User with this email already exists")
        
        # Hash password
        hashed_password = get_password_hash(user.password)
        
        # Create user data
        user_data = {
            "id": str(uuid.uuid4()),
            "email": user.email,
            "hashed_password": hashed_password,
            "full_name": user.full_name,
            "is_active": user.is_active,
            "is_superuser": user.is_superuser,
            "api_key": user.api_key,
            "api_key_created_at": user.api_key_created_at.isoformat() if user.api_key_created_at else None,
            "api_key_last_used": user.api_key_last_used.isoformat() if user.api_key_last_used else None,
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat()
        }
        
        created = await create_user(user_data)
        # Remove password from response
        created.pop("hashed_password", None)
        return created
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put(f"{settings.API_V1_STR}/users/me")
async def update_current_user(user_update: UserUpdate, current_user: Optional[Dict[str, Any]] = Depends(get_current_user_optional)):
    """Update current user"""
    try:
        user_id = current_user.get("id") if current_user else "user_1"
        
        update_data = user_update.model_dump(exclude_unset=True, exclude={"password"})
        
        # Hash password if provided
        if user_update.password:
            update_data["hashed_password"] = get_password_hash(user_update.password)
        
        update_data["updated_at"] = datetime.now(UTC).isoformat()
        
        updated = await update_user(user_id, update_data)
        updated.pop("hashed_password", None)
        return updated
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ========== AUTHENTICATION ==========
class LoginRequest(BaseModel):
    email: str
    password: str

class RegisterRequest(BaseModel):
    email: str
    full_name: str
    password: str

@app.post(f"{settings.API_V1_STR}/auth/register", response_model=Token)
async def register(register_data: RegisterRequest):
    """Register a new user and get access token"""
    try:
        # Check if user already exists
        existing_user = await get_user(register_data.email)
        if existing_user:
            raise HTTPException(status_code=400, detail="User with this email already exists")
        
        # Hash password
        hashed_password = get_password_hash(register_data.password)
        
        # Create user data
        user_data = {
            "id": str(uuid.uuid4()),
            "email": register_data.email,
            "hashed_password": hashed_password,
            "full_name": register_data.full_name,
            "is_active": True,
            "is_superuser": False,
            "api_key": None,
            "api_key_created_at": None,
            "api_key_last_used": None,
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat()
        }
        
        # Create user in database
        created_user = await create_user(user_data)
        
        # Create tokens
        access_token = create_access_token(str(created_user["id"]))
        refresh_token = create_refresh_token(str(created_user["id"]))
        
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer"
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post(f"{settings.API_V1_STR}/auth/login", response_model=Token)
async def login(login_data: LoginRequest):
    """Login and get access token"""
    try:
        user = await get_user(login_data.email)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid email or password")
        
        if not verify_password(login_data.password, user["hashed_password"]):
            raise HTTPException(status_code=401, detail="Invalid email or password")
        
        if not user.get("is_active", True):
            raise HTTPException(status_code=403, detail="User is inactive")
        
        # Create tokens
        access_token = create_access_token(str(user["id"]))
        refresh_token = create_refresh_token(str(user["id"]))
        
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer"
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ========== API KEYS CRUD ==========
@app.get(f"{settings.API_V1_STR}/api-keys")
async def get_api_keys(limit: int = 100):
    """Get all API keys"""
    try:
        response = supabase.table("api_keys").select("*").limit(limit).order("created_date", desc=True).execute()
        return response.data
    except Exception as e:
        error_msg = str(e)
        # If table doesn't exist, return empty array
        if "Could not find the table" in error_msg or "PGRST205" in error_msg:
            return []
        raise HTTPException(status_code=500, detail=error_msg)

@app.post(f"{settings.API_V1_STR}/api-keys")
async def create_api_key(api_key_data: Dict[str, Any]):
    """Create a new API key"""
    try:
        # Prepare the data
        api_key_data["id"] = api_key_data.get("id") or str(uuid.uuid4())
        api_key_data["created_date"] = api_key_data.get("created_date") or datetime.now(UTC).isoformat()
        api_key_data["updated_date"] = datetime.now(UTC).isoformat()
        
        # Ensure permissions is a list/array
        if "permissions" in api_key_data and not isinstance(api_key_data["permissions"], list):
            api_key_data["permissions"] = []
        
        # Convert expires_at to ISO format if it's a string
        if "expires_at" in api_key_data and api_key_data["expires_at"]:
            if isinstance(api_key_data["expires_at"], str):
                # Already in string format, keep it
                pass
            else:
                api_key_data["expires_at"] = api_key_data["expires_at"].isoformat()
        
        response = supabase.table("api_keys").insert(api_key_data).execute()
        return response.data[0] if response.data else api_key_data
    except Exception as e:
        error_msg = str(e)
        if "Could not find the table" in error_msg or "PGRST205" in error_msg:
            raise HTTPException(
                status_code=500,
                detail="API keys table does not exist. Please run the database migration script to create the required tables."
            )
        raise HTTPException(status_code=500, detail=error_msg)

@app.put(f"{settings.API_V1_STR}/api-keys/{{api_key_id}}")
async def update_api_key(api_key_id: str, api_key_data: Dict[str, Any]):
    """Update an API key"""
    try:
        api_key_data["updated_date"] = datetime.now(UTC).isoformat()
        response = supabase.table("api_keys").update(api_key_data).eq("id", api_key_id).execute()
        if not response.data:
            raise HTTPException(status_code=404, detail="API key not found")
        return response.data[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete(f"{settings.API_V1_STR}/api-keys/{{api_key_id}}")
async def delete_api_key(api_key_id: str):
    """Delete an API key"""
    try:
        response = supabase.table("api_keys").delete().eq("id", api_key_id).execute()
        return {"success": True, "message": "API key deleted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) 