from fastapi import FastAPI, HTTPException, status, UploadFile, File, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from .config import get_settings
from .models import InvoiceData
from .db import create_audit_log, get_audit_logs, update_user, supabase
from .services import process_invoice, get_num_pages, ProcessInvoiceResponse
from .logging_config import setup_logging, get_logger
from .routes.auth import router as auth_router
import sentry_sdk
import os
from datetime import datetime, UTC
from starlette.middleware.base import BaseHTTPMiddleware

settings = get_settings()
setup_logging()
logger = get_logger()

if settings.SENTRY_DSN:
    sentry_sdk.init(dsn=settings.SENTRY_DSN, traces_sample_rate=0.1)

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(title=settings.PROJECT_NAME)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

app.add_middleware(SecurityHeadersMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix=settings.API_V1_STR)

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_exception", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )

@app.post(f"{settings.API_V1_STR}/process-invoice", response_model=InvoiceData)
@limiter.limit("10/minute")
async def process_invoice_endpoint(
    request: Request,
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
        "created_at": datetime.now(UTC),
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

@app.get("/health")
async def health_check():
    return {"status": "ok"}

@app.get("/ready")
async def readiness_check():
    checks = {"api": "ok", "database": "unknown"}
    try:
        supabase.table("users").select("id").limit(1).execute()
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
        return {"status": "not ready", "checks": checks}, 503
    return {"status": "ready", "checks": checks}

@app.get(f"{settings.API_V1_STR}/audit-logs")
async def get_user_audit_logs(
    limit: int = 100
):
    logs = await get_audit_logs(None, limit)
    return logs