"""OralCare Secure API.

Deny by default (D5 2.3): only the routes in PUBLIC_ROUTES are reachable without a token; every other
router is mounted with the current_user dependency, and administrator routes add require_admin.
"""
import time
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .config import get_settings
from .context import client_ip, request_id
from .database import initialize_schema
from .logging_config import configure_logging
from .routers import admin, appointments, auth, documents, patients

settings = get_settings()
logger = configure_logging()
PUBLIC_ROUTES = {"/api/v1/health", "/api/v1/auth/token", "/api/v1/auth/refresh"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
    # The API only returns JSON and files, so it never needs to run scripts or be framed.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_schema(); yield


app = FastAPI(title="OralCare Secure API", version="0.3.0", lifespan=lifespan,
              docs_url=None if settings.is_production else "/docs", redoc_url=None,
              openapi_url=None if settings.is_production else "/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PATCH", "PUT"], allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
                   expose_headers=["Content-Disposition", "X-Request-ID"])


@app.middleware("http")
async def request_context(request: Request, call_next):
    # A server-generated request ID links the response, the application log and the audit trail.
    rid = uuid.uuid4().hex; request_id.set(rid); client_ip.set(request.client.host if request.client else None)
    started = time.perf_counter()
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS); response.headers["X-Request-ID"] = rid
    # Path only: query strings can contain search terms (patient names) and are never logged.
    logger.info("request", extra={"method": request.method, "path": request.url.path, "status": response.status_code,
                                  "duration_ms": round((time.perf_counter() - started) * 1000, 1), "user_id": getattr(request.state, "user_id", None)})
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Field locations and messages only: the submitted values (which may be passwords) are never echoed.
    errors = [{"loc": list(error.get("loc", [])), "msg": error.get("msg", "Invalid value")} for error in exc.errors()]
    logger.info("validation_failed", extra={"method": request.method, "path": request.url.path, "status": 422})
    return JSONResponse(status_code=422, content={"detail": errors, "request_id": request_id.get()})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    """SR-11: a generic message and the request ID; the stack trace stays in the server log."""
    logger.error("unhandled_exception", exc_info=exc, extra={"method": request.method, "path": request.url.path, "status": 500})
    return JSONResponse(status_code=500, content={"detail": "An unexpected error occurred", "request_id": request_id.get()},
                        headers={**SECURITY_HEADERS, "X-Request-ID": request_id.get() or ""})


@app.get("/api/v1/health")
def health(): return {"status": "ok"}


app.include_router(auth.public)
app.include_router(auth.protected)
app.include_router(admin.router)
app.include_router(patients.router)
app.include_router(appointments.router)
app.include_router(documents.router)
