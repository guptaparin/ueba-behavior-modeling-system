"""FastAPI application."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app.csv_import import CsvError
from app.engine import Engine, Invalid, NotFound
from app.live import Hub
from app.routes import UI_ORIGIN, router

DATA_DIR = Path(__file__).parent.parent / "data"


def create_app(data_dir: str | Path = DATA_DIR, tick_seconds: float = 4.0) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = Engine(data_dir)
        app.state.hub = Hub(app.state.engine, tick_seconds)
        yield
        app.state.engine.close()

    app = FastAPI(title="UEBA API", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=[UI_ORIGIN], allow_methods=["*"], allow_headers=["*"])
    # Stops another website reaching this local server by pointing its own domain at it.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(NotFound)
    def not_found(request: Request, error: NotFound):
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(Invalid)
    def invalid(request: Request, error: Invalid):
        return JSONResponse({"detail": str(error)}, status_code=422)

    @app.exception_handler(CsvError)
    def bad_csv(request: Request, error: CsvError):
        return JSONResponse({"detail": {"message": str(error), "errors": error.errors}}, status_code=422)

    app.include_router(router)
    return app


app = create_app()
