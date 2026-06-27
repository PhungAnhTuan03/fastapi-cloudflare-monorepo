import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from core.database import initialize_database, reset_runtime_env, set_runtime_env
from routers import admin, auth, business, learning, marketplace, payments, public


app = FastAPI(
    title="My Business API",
    description="FastAPI backend migrated module-by-module from my-business.",
    version="1.0.0",
)

allowed_origins = [
    "http://127.0.0.1:4322",
    "http://127.0.0.1:4323",
    "http://localhost:4322",
    "http://localhost:4323",
    "https://my-business.patbusiness.workers.dev",
    "https://my-business-fastapi-web.patbusiness.workers.dev",
]
allowed_origins.extend(origin.strip() for origin in os.getenv("APP_ALLOWED_ORIGINS", "").split(",") if origin.strip())

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def cloudflare_bindings(request: Request, call_next):
    token = set_runtime_env(request.scope.get("env"))
    try:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response
    finally:
        reset_runtime_env(token)


@app.on_event("startup")
async def startup() -> None:
    initialize_database()


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "my-business-api", "status": "ok", "docs": "/docs"}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "runtime": "fastapi"}


app.include_router(auth.router)
app.include_router(business.router)
app.include_router(marketplace.router)
app.include_router(payments.router)
app.include_router(learning.router)
app.include_router(admin.router)
app.include_router(public.router)
app.include_router(public.media_router)


try:
    import asgi
    from workers import WorkerEntrypoint

    class Default(WorkerEntrypoint):
        async def fetch(self, request):
            return await asgi.process_request(app, request, self.env, self.ctx)
except ImportError:
    # Local Uvicorn does not need the Cloudflare Worker entrypoint.
    pass
