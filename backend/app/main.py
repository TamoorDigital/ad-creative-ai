import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.middleware import RateLimitMiddleware
from app.db.session import engine, Base
from app.auth.router import router as auth_router
from app.wallet.router import router as wallet_router
from app.payments.router import router as payments_router
from app.referrals.router import router as referrals_router
from app.generation.router import router as generation_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Apply global CORS configurations
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust in production environments
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Apply custom Rate Limiting middleware
app.add_middleware(RateLimitMiddleware)

# Mount Static Uploads Folder
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=settings.UPLOAD_DIR), name="static")

# Include Modular Routers
app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(wallet_router, prefix=settings.API_V1_STR)
app.include_router(payments_router, prefix=settings.API_V1_STR)
app.include_router(referrals_router, prefix=settings.API_V1_STR)
app.include_router(generation_router, prefix=settings.API_V1_STR)

@app.on_event("startup")
async def startup_event():
    """Initializes tables on startup if they do not exist."""
    async with engine.begin() as conn:
        # Create tables from models registered on Base
        await conn.run_sync(Base.metadata.create_all)

@app.get("/")
def read_root():
    return {"message": "Welcome to Ad Creative AI SaaS API", "docs": "/docs"}
