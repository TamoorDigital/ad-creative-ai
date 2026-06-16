import os
from pydantic_settings import BaseSettings
from pydantic import Field

class Settings(BaseSettings):
    PROJECT_NAME: str = "Copixa SaaS"
    API_V1_STR: str = "/api/v1"
    
    # Database Settings
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/adcreativeai",
        description="Async PostgreSQL connection URL"
    )
    SYNC_DATABASE_URL: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/adcreativeai",
        description="Sync PostgreSQL connection URL for Celery / migrations"
    )
    
    # Cache & Queue
    REDIS_URL: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL"
    )
    
    # Security Settings
    JWT_SECRET: str = Field(
        default="SUPER_SECRET_JWT_SIGNING_KEY_MUST_BE_CHANGED_IN_PRODUCTION",
        description="Secret key for JWT generation"
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    
    # Rate Limiting
    RATE_LIMIT_LIMIT: int = 60  # requests per minute
    
    # Third-Party APIs
    GEMINI_API_KEY: str = Field(
        default="GEMINI_API_KEY_HERE",
        description="Google AI Studio Gemini API Key"
    )
    REPLICATE_API_TOKEN: str = Field(
        default="REPLICATE_API_TOKEN_HERE",
        description="Replicate API Token for FLUX generation"
    )
    
    # Cashmaal Payments
    CASHMAAL_WEB_ID: str = Field(
        default="CASHMAAL_WEB_ID_HERE",
        description="Cashmaal Merchant Website ID"
    )
    CASHMAAL_SECRET: str = Field(
        default="CASHMAAL_IPN_SECRET_HERE",
        description="Cashmaal IPN secret key / key check"
    )
    CASHMAAL_SUCCESS_URL: str = Field(
        default="http://localhost:3000/dashboard?payment=success",
        description="Redirect page on successful payment"
    )
    CASHMAAL_CANCEL_URL: str = Field(
        default="http://localhost:3000/dashboard?payment=cancel",
        description="Redirect page on cancelled payment"
    )
    
    # Static Assets & Storage
    UPLOAD_DIR: str = Field(
        default="uploads",
        description="Local folder to store uploaded product images"
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True

settings = Settings()

# Ensure upload directory exists
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
