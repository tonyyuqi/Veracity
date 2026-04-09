import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from config import cfg
from database import init_db, vacuum
from errors import register_exception_handlers
from routes.auth import router as auth_router
from routes.devices import router as devices_router
from routes.packets import router as packets_router
from routes.users import router as users_router
from services.queue import purge_all_expired

# Configure root logger — all modules inherit this level.
# verbose=false (default) → WARNING only; verbose=true → DEBUG
logging.basicConfig(
    level=logging.DEBUG if cfg.app.verbose else logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    maintenance_task = asyncio.create_task(_periodic_queue_maintenance())
    yield
    maintenance_task.cancel()
    try:
        await maintenance_task
    except asyncio.CancelledError:
        pass


async def _periodic_queue_maintenance() -> None:
    interval = cfg.queue.maintenance_interval_seconds
    while True:
        await asyncio.sleep(interval)
        try:
            purged = purge_all_expired()
            if purged > 0:
                logger.info("queue.maintenance: purged %d expired packets", purged)
            await asyncio.to_thread(vacuum)
        except Exception as exc:
            logger.warning("queue.maintenance: %s", exc)


app = FastAPI(title=cfg.app.name, lifespan=lifespan)

register_exception_handlers(app)
app.include_router(auth_router)
app.include_router(devices_router)
app.include_router(packets_router)
app.include_router(users_router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
