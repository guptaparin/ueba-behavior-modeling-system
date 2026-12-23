"""Generate the demo data, train the models and report how well they did."""

import argparse
import json
import statistics
import time
from pathlib import Path

from app import db, model
from app.features import previous_sessions
from app.generator import generate_dataset

DATA_DIR = Path(__file__).parent / "data"


def time_single_events(bundle, sessions, previous, count: int = 30) -> list[float]:
    """Milliseconds to score and explain one event, as the simulator does."""
    bundle.explainer  # built once at load, so not part of per-event time
    timings = []
    for i in range(len(sessions) - count, len(sessions)):
        start = time.perf_counter()
        bundle.score(sessions[i], previous[i])
        bundle.explain(sessions[i], previous[i])
        timings.append((time.perf_counter() - start) * 1000)
    return timings


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    seed = parser.parse_args().seed

    started = time.perf_counter()
    dataset = generate_dataset(seed=seed)
    bundle = model.train(dataset, seed=seed)
    model.save(bundle, DATA_DIR / "model.joblib")
    (DATA_DIR / "metrics.json").write_text(json.dumps(bundle.metrics, indent=2))

    conn = db.connect(DATA_DIR / "ueba.db")
    db.save_dataset(conn, "Demo data", "synthetic", dataset.users, dataset.sessions)
    conn.close()

    timings = time_single_events(bundle, dataset.sessions, previous_sessions(dataset.sessions))
    print(json.dumps(bundle.metrics, indent=2))
    print(f"\n{len(dataset.users)} users, {len(dataset.sessions)} sessions, "
          f"trained and evaluated in {time.perf_counter() - started:.1f}s")
    print(f"Score + explain one event: median {statistics.median(timings):.0f} ms, max {max(timings):.0f} ms")


if __name__ == "__main__":
    main()
