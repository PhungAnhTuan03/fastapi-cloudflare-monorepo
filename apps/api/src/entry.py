from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from core.database import initialize_database, reset_runtime_env, set_runtime_env
from routers import admin, auth, business, learning, marketplace, public


app = FastAPI(
    title="My Business API",
    description="FastAPI backend migrated module-by-module from my-business.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:4322", "http://localhost:4322"],
    allow_origin_regex=r"https://[a-z0-9.-]+\.workers\.dev",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def cloudflare_bindings(request: Request, call_next):
    token = set_runtime_env(request.scope.get("env"))
    try:
        return await call_next(request)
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
