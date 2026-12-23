"""FastAPI application."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app.csv_import import MAX_BYTES, CsvError
from app.engine import Engine, Invalid, NotFound, Unavailable
from app.live import Hub
from app.routes import UI_ORIGIN, router

DATA_DIR = Path(__file__).parent.parent / "data"
# The CSV limit plus room for the multipart wrapping.
MAX_BODY = MAX_BYTES + 1024 * 1024


def create_app(data_dir: str | Path = DATA_DIR, tick_seconds: float = 4.0) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = Engine(data_dir)
        app.state.hub = Hub(app.state.engine, tick_seconds)
        yield
        app.state.engine.close()

    app = FastAPI(title="UEBA API", lifespan=lifespan)

    # Added first so it sits inside CORS and the dashboard can read the refusal.
    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > MAX_BODY:
            return JSONResponse({"detail": "File is larger than 20 MB"}, status_code=413)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=[UI_ORIGIN], allow_methods=["*"], allow_headers=["*"])
    # Stops another website reaching this local server by pointing its own domain at it.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(NotFound)
    def not_found(request: Request, error: NotFound):
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(Invalid)
    def invalid(request: Request, error: Invalid):
        return JSONResponse({"detail": str(error)}, status_code=422)

    @app.exception_handler(Unavailable)
    def unavailable(request: Request, error: Unavailable):
        return JSONResponse({"detail": str(error)}, status_code=503)

    @app.exception_handler(CsvError)
    def bad_csv(request: Request, error: CsvError):
        return JSONResponse({"detail": {"message": str(error), "errors": error.errors}}, status_code=422)

    app.include_router(router)
    return app


app = create_app()
