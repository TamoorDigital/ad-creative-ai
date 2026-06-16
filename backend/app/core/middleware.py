from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response, JSONResponse
import redis
from app.core.config import settings

class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        # Initialize sync Redis connection pool
        self.redis = redis.from_url(settings.REDIS_URL, decode_responses=True)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Apply rate limiting only to API endpoints
        if request.url.path.startswith(settings.API_V1_STR):
            # Extract client IP, accounting for standard load balancer headers
            ip = request.headers.get("x-forwarded-for")
            if ip:
                ip = ip.split(",")[0].strip()
            else:
                ip = request.client.host if request.client else "unknown"

            key = f"rate_limit:{ip}"
            try:
                # Atomically increment rate limit counters
                pipe = self.redis.pipeline()
                pipe.incr(key)
                pipe.expire(key, 60, nx=True)  # Set 60s TTL if it doesn't exist
                result = pipe.execute()
                count = result[0]
                
                if count > settings.RATE_LIMIT_LIMIT:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Too many requests. Please try again in a minute."}
                    )
            except Exception as e:
                # Log the error but do not disrupt client request if Redis is down
                import sys
                print(f"Rate Limiting Error (Redis Connection issue): {e}", file=sys.stderr)

        # Append standard security headers to all responses
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self';"
        return response
