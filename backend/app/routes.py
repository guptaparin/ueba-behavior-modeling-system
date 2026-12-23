"""HTTP endpoints."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse, StreamingResponse

from app import csv_import
from app.cities import CITIES
from app.engine import Engine
from app.scenarios import PRESETS, RANGES
from app.schemas import SimulatorRun, Triage

UI_ORIGIN = "http://localhost:3000"


def guard(request: Request) -> None:
    """There are no accounts, so refuse changes sent by any other web page."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin not in (None, UI_ORIGIN):
        raise HTTPException(403, "Requests from this origin are not allowed")


def guard_stream(request: Request) -> None:
    """Listening makes the server write live events, so this GET is guarded too."""
    origin = request.headers.get("origin")
    # The UI itself is "cross-site" (localhost calling 127.0.0.1) but always sends its Origin.
    foreign = origin != UI_ORIGIN if origin else request.headers.get("sec-fetch-site") == "cross-site"
    if foreign:
        raise HTTPException(403, "Requests from this origin are not allowed")


def any_engine(request: Request) -> Engine:
    return request.app.state.engine


def ready(engine: Engine = Depends(any_engine)) -> Engine:
    with engine.lock:  # a dataset switch holds this while there is briefly no model
        loaded = engine.bundle is not None
    if not loaded:
        raise HTTPException(503, "No trained model. Run train.py first.")
    return engine


router = APIRouter(prefix="/api", dependencies=[Depends(guard)])


@router.get("/health")
def health(engine: Engine = Depends(any_engine)) -> dict:
    with engine.lock:
        loaded = engine.bundle is not None
        return {
            "status": "ok",
            "model_loaded": loaded,
            "dataset": engine.dataset | {"events": engine.total()} if loaded else None,
        }


@router.get("/summary")
def summary(engine: Engine = Depends(ready)) -> dict:
    return engine.summary()


@router.get("/events")
def events(
    severity: Literal["Low", "Medium", "High"] | None = None,
    view: Literal["all", "anomalies", "normal"] = "all",
    search: str = Query("", max_length=100),
    user: str | None = None,
    status: Literal["new", "escalated", "safe", "locked"] | None = None,
    cursor: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    engine: Engine = Depends(ready),
) -> dict:
    return engine.events(severity=severity, view=view, search=search, user=user, status=status,
                         cursor=cursor, limit=limit)


@router.get("/events/{event_id}")
def event(event_id: int, engine: Engine = Depends(ready)) -> dict:
    return engine.detail(event_id)


@router.post("/events/{event_id}/triage")
def triage(event_id: int, body: Triage, engine: Engine = Depends(ready)) -> dict:
    return engine.set_triage(event_id, body.action)


@router.get("/users/{user_id:path}/baseline")
def baseline(user_id: str, engine: Engine = Depends(ready)) -> dict:
    return engine.baseline(user_id)


@router.get("/simulator/scenarios")
def scenario_list(engine: Engine = Depends(ready)) -> dict:
    return {
        "presets": [{"id": k, "name": v} for k, v in PRESETS.items()],
        "ranges": {k: {"min": low, "max": high} for k, (low, high) in RANGES.items()},
        "locations": sorted(CITIES),
    }


@router.post("/simulator/run")
def run_simulator(body: SimulatorRun, engine: Engine = Depends(ready)) -> dict:
    return engine.simulate(body.user_id, body.preset, body.params.overrides(), body.save)


@router.get("/metrics")
def metrics(engine: Engine = Depends(ready)) -> dict:
    return engine.metrics()


@router.get("/datasets")
def datasets(engine: Engine = Depends(ready)) -> list[dict]:
    return engine.datasets()


@router.get("/datasets/template")
def template() -> PlainTextResponse:
    return PlainTextResponse(csv_import.TEMPLATE, media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="ueba-template.csv"'})


@router.post("/datasets")
def upload(file: UploadFile, engine: Engine = Depends(ready)) -> dict:
    # Only a label for the dataset; never used as a path.
    name = "".join(c for c in (file.filename or "") if c.isprintable())[-80:] or "upload.csv"
    return engine.import_csv(name, file.file.read(csv_import.MAX_BYTES + 1))


@router.post("/datasets/{dataset_id}/activate")
def activate(dataset_id: int, engine: Engine = Depends(any_engine)) -> list[dict]:
    engine.activate(dataset_id)
    return engine.datasets()


@router.get("/stream", dependencies=[Depends(guard_stream)])
def stream(request: Request, engine: Engine = Depends(ready)) -> StreamingResponse:
    return StreamingResponse(request.app.state.hub.stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
