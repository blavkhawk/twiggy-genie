from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.auth import router as auth_router
from app.api.cart import router as cart_router
from app.api.chat import router as chat_router
from app.api.eval import router as eval_router
from app.api.menus import router as menus_router
from app.api.orders import router as orders_router
from app.api.restaurants import router as restaurants_router
from app.api.users import router as users_router
from app.core.config import settings
from app.core.database import test_database_connection
from app.mcp.transport import mcp_asgi_app


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with mcp_asgi_app.lifespan():
        yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered food ordering platform with MCP integration",
    debug=settings.DEBUG,
    lifespan=lifespan,
)


# Environment-driven CORS allowlist (no unrestricted wildcard in production).
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.CORS_ALLOWED_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "Mcp-Session-Id",
        "Last-Event-ID",
        "X-Eval-Key",
    ],
    expose_headers=["Mcp-Session-Id", "Retry-After"],
)

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(eval_router)
app.include_router(restaurants_router)
app.include_router(menus_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(chat_router)


@app.get("/")
async def root():
    return {
        "message": "Welcome to Twiggy Genie API",
        "status": "running",
        "version": settings.APP_VERSION,
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "twiggy-genie-backend",
    }


@app.get("/health/db")
async def database_health_check():
    try:
        result = test_database_connection()
        return {
            "status": "connected",
            "database": "postgresql",
            "test_query": result,
        }
    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "database": "unavailable",
                "message": "Database readiness check failed",
            },
        )


# Mounted last so all REST routes take precedence and exact POST /mcp has no 307 redirect.
app.mount("/", mcp_asgi_app)
