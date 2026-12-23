import asyncio
import json
import socket
import sqlite3
import threading
import time
from dataclasses import replace

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app import db, model
from app.features import previous_sessions
from app.live import Hub
from app.main import create_app
from app.routes import ready
from app.scenarios import PRESETS


def build_data_dir(path, dataset, bundle):
    model.save(bundle, path / "model.joblib")
    conn = db.connect(path / "ueba.db")
    db.save_dataset(conn, "Demo data", "synthetic", dataset.users, dataset.sessions)
    conn.close()
    return path


def open_client(data_dir, **options):
    return TestClient(create_app(data_dir, **options), base_url="http://127.0.0.1")


@pytest.fixture
def data_dir(tmp_path, dataset, bundle):
    return build_data_dir(tmp_path, dataset, bundle)


@pytest.fixture
def client(data_dir):
    with open_client(data_dir) as c:
        yield c


def get(client, url, **params):
    response = client.get(url, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def simulate(client, user_id, preset, save=False, **params):
    response = client.post("/api/simulator/run",
                           json={"user_id": user_id, "preset": preset, "save": save, "params": params})
    assert response.status_code == 200, response.text
    return response.json()


def test_health_reports_the_model_and_dataset(client, dataset):
    body = get(client, "/api/health")
    assert body["status"] == "ok" and body["model_loaded"]
    assert body["dataset"]["kind"] == "synthetic"
    assert body["dataset"]["events"] == len(dataset.sessions)


def test_without_a_model_there_are_no_scores(tmp_path):
    with open_client(tmp_path) as c:
        assert not c.get("/api/health").json()["model_loaded"]
        assert c.get("/api/events").status_code == 503


def test_feed_scores_come_from_the_model(client, dataset, bundle):
    items = get(client, "/api/events", limit=20)["items"]
    previous = previous_sessions(dataset.sessions)
    expected = [bundle.score(s, p) for s, p in zip(dataset.sessions[-20:], previous[-20:])]
    assert [e["score"] for e in items] == [r.score for r in reversed(expected)]
    assert [e["level"] for e in items] == [r.level for r in reversed(expected)]


def test_a_different_model_file_changes_the_scores(tmp_path, dataset, bundle):
    build_data_dir(tmp_path, dataset, bundle)

    def scores():
        with open_client(tmp_path) as c:
            return [e["score"] for e in get(c, "/api/events", limit=200)["items"]]

    before = scores()
    model.save(model.train(dataset, seed=5), tmp_path / "model.joblib")
    assert scores() != before


def test_feed_pages_without_gaps_or_repeats(client):
    first = get(client, "/api/events", limit=5)
    second = get(client, "/api/events", limit=5, cursor=first["next_cursor"])
    ids = [e["id"] for e in first["items"] + second["items"]]
    assert ids == sorted(ids, reverse=True) and len(set(ids)) == 10


def test_feed_filters(client, dataset):
    high = get(client, "/api/events", severity="High", limit=200)["items"]
    assert high and {e["level"] for e in high} == {"High"}
    anomalies = get(client, "/api/events", view="anomalies", limit=200)["items"]
    assert all(e["level"] != "Low" or e["unseen_pattern"] for e in anomalies)
    normal = get(client, "/api/events", view="normal", limit=200)["items"]
    assert all(e["level"] == "Low" and not e["unseen_pattern"] for e in normal)
    total = get(client, "/api/events")["total"]
    assert total == sum(get(client, "/api/events", view=v)["total"] for v in ("anomalies", "normal"))
    user = dataset.users[3].user_id
    assert {e["user_id"] for e in get(client, "/api/events", user=user)["items"]} == {user}
    assert {e["user_id"] for e in get(client, "/api/events", search=user.upper())["items"]} == {user}
    assert get(client, "/api/events", search="no-such-thing")["total"] == 0
    assert client.get("/api/events", params={"severity": "Severe"}).status_code == 422
    assert client.get("/api/events", params={"limit": 100000}).status_code == 422


def test_badged_normal_events_count_as_anomalies(client):
    anomalies, cursor = [], None
    while True:
        page = get(client, "/api/events", view="anomalies", limit=200, **({"cursor": cursor} if cursor else {}))
        anomalies += page["items"]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert any(e["level"] == "Low" and e["unseen_pattern"] for e in anomalies)


def test_summary_counts_match_the_feed(client, dataset):
    summary = get(client, "/api/summary")
    assert summary["total"] == len(dataset.sessions) == sum(summary["levels"].values())
    assert summary["levels"]["High"] == get(client, "/api/events", severity="High")["total"]
    assert summary["anomalies"] == get(client, "/api/events", view="anomalies")["total"]
    risks = [u["risk"] for u in summary["users"]]
    assert len(risks) == len(dataset.users) and risks == sorted(risks, reverse=True)


def test_detail_explains_the_listed_score(client):
    listed = get(client, "/api/events", severity="High", limit=1)["items"][0]
    detail = get(client, f"/api/events/{listed['id']}")
    assert detail["score"] == listed["score"]
    parts = detail["explanation"]
    total = parts["base_points"] + parts["iso_points"] + sum(c["points"] for c in parts["contributions"])
    assert abs(total - detail["raw_score"]) < 0.01
    assert {row["label"] for row in detail["comparison"]} >= {"Login time", "Device", "Location"}
    assert any(row["unusual"] for row in detail["comparison"])
    assert detail["history"] == [] and detail["status"] == "new"
    assert client.get("/api/events/99999999").status_code == 404


def test_scored_events_carry_the_thresholds_that_set_their_level(client, dataset, bundle):
    expected = {"medium": bundle.thresholds[0], "high": bundle.thresholds[1]}
    event_id = get(client, "/api/events", limit=1)["items"][0]["id"]
    assert get(client, f"/api/events/{event_id}")["thresholds"] == expected
    assert simulate(client, dataset.users[0].user_id, "typical")["thresholds"] == expected


def test_triage_is_saved_and_leaves_scores_alone(data_dir):
    with open_client(data_dir) as c:
        event = get(c, "/api/events", severity="High", limit=1)["items"][0]
        url = f"/api/events/{event['id']}/triage"
        assert c.post(url, json={"action": "escalate"}).json()["status"] == "escalated"
        assert c.post(url, json={"action": "delete"}).status_code == 422
    with open_client(data_dir) as c:
        detail = get(c, f"/api/events/{event['id']}")
        assert detail["status"] == "escalated" and detail["score"] == event["score"]
        assert [h["action"] for h in detail["history"]] == ["escalate"]
        assert event["id"] in [e["id"] for e in get(c, "/api/events", status="escalated")["items"]]
        assert c.post(f"/api/events/{event['id']}/triage", json={"action": "reopen"}).json()["status"] == "new"


def test_user_baseline(client, dataset):
    user = dataset.users[0].user_id
    body = get(client, f"/api/users/{user}/baseline")
    assert body["session_count"] > 0 and body["devices"] and body["locations"]
    assert body["recent"] and all(0 <= r["score"] <= 100 for r in body["recent"])
    assert client.get("/api/users/nobody/baseline").status_code == 404


def test_every_preset_scores_above_the_users_typical_session(client, dataset):
    scenarios = get(client, "/api/simulator/scenarios")
    assert {p["id"] for p in scenarios["presets"]} == set(PRESETS)
    assert len(PRESETS) == 6  # typical + five attacks
    assert scenarios["ranges"] and "Tokyo" in scenarios["locations"]
    for user in [u.user_id for u in dataset.users[:4]]:
        typical = simulate(client, user, "typical")["score"]
        for preset in PRESETS:
            if preset != "typical":
                assert simulate(client, user, preset)["score"] > typical, (user, preset)


def test_tuning_changes_the_score(client, dataset):
    user = dataset.users[0].user_id
    calm = simulate(client, user, "typical")
    noisy = simulate(client, user, "typical", failed_attempts=25, files_accessed=2000, device="new")
    assert noisy["score"] > calm["score"]
    assert noisy["params"]["failed_attempts"] == 25
    travel = simulate(client, user, "impossible_travel")
    later = simulate(client, user, "impossible_travel", travel_gap_hours=None, hour=travel["params"]["hour"])
    assert later["params"]["travel_gap_hours"] is None


def test_simulator_rejects_bad_input(client, dataset):
    user = dataset.users[0].user_id

    def status(body):
        return client.post("/api/simulator/run", json=body).status_code

    assert status({"user_id": "nobody", "preset": "typical"}) == 404
    assert status({"user_id": user, "preset": "nope"}) == 422
    assert status({"user_id": user, "preset": "typical", "params": {"hour": 30}}) == 422
    assert status({"user_id": user, "preset": "typical", "params": {"location": "Atlantis"}}) == 422
    assert status({"user_id": user, "preset": "typical", "params": {"surprise": 1}}) == 422


def test_preview_saves_nothing(client, dataset):
    before = get(client, "/api/events")["total"]
    assert simulate(client, dataset.users[0].user_id, "brute_force")["event_id"] is None
    assert get(client, "/api/events")["total"] == before


def test_saved_simulation_reaches_the_feed_and_survives_restart(data_dir, dataset):
    user = dataset.users[0].user_id
    with open_client(data_dir) as c:
        run = simulate(c, user, "brute_force", save=True)
        top = get(c, "/api/events", limit=1)["items"][0]
        assert top["id"] == run["event_id"] and top["score"] == run["score"]
    with open_client(data_dir) as c:
        assert get(c, f"/api/events/{run['event_id']}")["score"] == run["score"]


def learn_device(c, user, uses):
    for _ in range(uses):
        simulate(c, user, "typical", save=True, device="new", device_name="NEW-LAPTOP")


def new_device_value(c, user):
    run = simulate(c, user, "typical", device="new", device_name="NEW-LAPTOP")
    return next(x for x in run["explanation"]["contributions"] if x["feature"] == "new_device")["value"]


def test_live_events_teach_devices_and_the_memory_persists(data_dir, dataset):
    user = dataset.users[0].user_id
    with open_client(data_dir) as c:
        learn_device(c, user, 4)
        assert new_device_value(c, user) == 1  # previews never count towards trust
        assert new_device_value(c, user) == 1
        learn_device(c, user, 1)
        assert new_device_value(c, user) == 0
    with open_client(data_dir) as c:
        assert new_device_value(c, user) == 0


def test_live_events_are_scored_and_mostly_normal(client, dataset):
    engine = client.app.state.engine
    before = get(client, "/api/events")["total"]
    made = [engine.live_event() for _ in range(120)]
    assert get(client, "/api/events")["total"] == before + 120
    assert all(0 <= e["score"] <= 100 for e in made)
    times = [e["login_time"] for e in made]
    assert times == sorted(times)
    quiet = sum(e["level"] == "Low" for e in made) / len(made)
    assert 0.7 <= quiet <= 0.95, quiet


def test_metrics_are_the_models_own(client, bundle):
    assert get(client, "/api/metrics") == json.loads(json.dumps(bundle.metrics))


def test_other_origins_and_hosts_are_refused(client):
    event = get(client, "/api/events", limit=1)["items"][0]
    url = f"/api/events/{event['id']}/triage"
    body = {"action": "escalate"}
    assert client.post(url, json=body, headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.post(url, json=body, headers={"Origin": "http://localhost:3000"}).status_code == 200
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400


def test_stream_delivers_a_scored_event(data_dir):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = create_app(data_dir, tick_seconds=0.05)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 20
        while not server.started:
            assert time.time() < deadline, "server did not start"
            time.sleep(0.05)
        ui = {"Origin": "http://localhost:3000", "Sec-Fetch-Site": "cross-site"}
        with httpx.stream("GET", f"http://127.0.0.1:{port}/api/stream", headers=ui, timeout=10) as response:
            assert response.headers["content-type"].startswith("text/event-stream")
            line = next(x for x in response.iter_lines() if x.startswith("data:"))
        event = json.loads(line[5:])
        assert 0 <= event["score"] <= 100 and event["id"]
        # Nobody connected: the ticker stops making events.
        time.sleep(0.5)
        total = app.state.engine.total()
        time.sleep(0.5)
        assert app.state.engine.total() == total
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def test_health_waits_while_a_dataset_is_loading(client):
    """Mid-switch the engine has no model; the dashboard must not see that."""
    engine = client.app.state.engine
    seen = {}
    with engine.lock:
        bundle, engine.bundle = engine.bundle, None
        request = threading.Thread(target=lambda: seen.update(client.get("/api/health").json()))
        request.start()
        time.sleep(0.3)
        engine.bundle = bundle
    request.join(timeout=10)
    assert seen["model_loaded"] is True


def travel_speed(result) -> float:
    return next(c["value"] for c in result["explanation"]["contributions"] if c["feature"] == "travel_speed_kmh")


def test_impossible_travel_still_travels_after_it_is_saved(client, dataset):
    user = dataset.users[0].user_id
    first = simulate(client, user, "impossible_travel", save=True)
    again = simulate(client, user, "impossible_travel")
    assert travel_speed(first) > 900 and travel_speed(again) > 900
    assert again["params"]["location"] != first["params"]["location"]


def test_metrics_mid_switch_is_unavailable_not_a_crash(client):
    engine = client.app.state.engine
    client.app.dependency_overrides[ready] = lambda: engine  # passed the check, then the switch began
    bundle, engine.bundle = engine.bundle, None
    try:
        assert client.get("/api/metrics").status_code == 503
    finally:
        engine.bundle = bundle


def test_a_user_id_with_a_slash_has_a_baseline(tmp_path, dataset, bundle):
    name = dataset.users[0].user_id
    renamed = replace(dataset,
                      users=[replace(u, user_id=f"CORP/{u.user_id}") for u in dataset.users],
                      sessions=[replace(s, user_id=f"CORP/{s.user_id}") for s in dataset.sessions])
    build_data_dir(tmp_path, renamed, bundle)
    with open_client(tmp_path) as c:
        assert get(c, f"/api/users/CORP%2F{name}/baseline")["user_id"] == f"CORP/{name}"


@pytest.mark.parametrize("headers", [{"Origin": "http://evil.example"}, {"Sec-Fetch-Site": "cross-site"}])
def test_other_websites_cannot_start_the_stream(client, headers):
    # The stream writes new events, so it is guarded like any other change.
    assert client.get("/api/stream", headers=headers).status_code == 403


def test_the_ticker_survives_a_failed_event():
    class Flaky:
        calls = 0

        def live_event(self):
            self.calls += 1
            if self.calls == 1:
                raise sqlite3.OperationalError("database is locked")
            return {"id": self.calls}

    async def first_event():
        stream = Hub(Flaky(), 0.01).stream()
        await anext(stream)  # the ": connected" comment
        try:
            return await asyncio.wait_for(anext(stream), 5)
        finally:
            await stream.aclose()

    assert asyncio.run(first_event()) == 'data: {"id": 2}\n\n'


def test_an_oversized_body_is_refused_before_it_is_read(client):
    response = client.post("/api/datasets", files={"file": ("big.csv", b"x" * 23_000_000, "text/csv")})
    assert response.status_code == 413, response.text
