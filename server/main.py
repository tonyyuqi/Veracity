import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from config import cfg
from database import init_db
from errors import register_exception_handlers
from routes.auth import router as auth_router
from routes.devices import router as devices_router
from routes.packets import router as packets_router

# Configure root logger — all modules inherit this level.
# verbose=false (default) → WARNING only; verbose=true → DEBUG
logging.basicConfig(
    level=logging.DEBUG if cfg.app.verbose else logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title=cfg.app.name, lifespan=lifespan)

register_exception_handlers(app)
app.include_router(auth_router)
app.include_router(devices_router)
app.include_router(packets_router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
