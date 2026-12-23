import csv
import io

import pytest

from app import csv_import
from app.generator import generate_dataset
from tests.test_api import build_data_dir, get, open_client, simulate

COLUMNS = ["user_id", "login_time", "logout_time", "ip_address", "location", "device", "failed_attempts",
           "files_accessed", "data_mb", "sensitive_files", "risk_label"]


def to_csv(sessions, labels=True, header=COLUMNS, **override) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    for s in sessions:
        row = {c: getattr(s, c) for c in COLUMNS}
        row["login_time"], row["logout_time"] = s.login_time.isoformat(), s.logout_time.isoformat()
        if not labels:
            row["risk_label"] = ""
        row.update(override)
        writer.writerow([row[c] for c in COLUMNS])
    return out.getvalue().encode()


@pytest.fixture(scope="module")
def sample():
    return generate_dataset(seed=23, n_users=8)


@pytest.fixture
def client(tmp_path, dataset, bundle):
    build_data_dir(tmp_path, dataset, bundle)
    with open_client(tmp_path) as c:
        yield c


def upload(client, content, name="logs.csv"):
    return client.post("/api/datasets", files={"file": (name, content, "text/csv")})


def rejected(client, content) -> str:
    before = get(client, "/api/health")["dataset"]
    response = upload(client, content)
    assert response.status_code == 422, response.text
    assert get(client, "/api/health")["dataset"] == before, "a failed upload must change nothing"
    return response.json()["detail"]["message"]


def row(**over) -> str:
    values = dict(user_id="u1", login_time="2026-10-01 09:00", logout_time="2026-10-01 13:00",
                  ip_address="10.0.0.1", location="Mumbai", device="LT-1", failed_attempts="0",
                  files_accessed="10", data_mb="5.5")
    values.update(over)
    return ",".join(str(v) for v in values.values())


HEADER = "user_id,login_time,logout_time,ip_address,location,device,failed_attempts,files_accessed,data_mb"


def parse(*rows, header=HEADER):
    return csv_import.parse("\n".join([header, *rows]).encode())


def test_aliases_and_city_coordinates():
    header = "Username,Login,Logout,IP,City,Device ID,Failed Logins,Files,MB Transferred"
    got = parse(*[row() for _ in range(25)], header=header)
    assert len(got.sessions) == 25 and got.sessions[0].user_id == "u1"
    assert got.sessions[0].latitude == pytest.approx(19.076)
    assert got.users[0].home_city == "Mumbai" and got.errors == []


def test_timezones_are_converted_to_utc():
    got = parse(*[row(login_time="2026-10-01T09:00:00+05:30", logout_time="2026-10-01T13:00:00+05:30")] * 25)
    assert got.sessions[0].login_time.hour == 3 and got.sessions[0].login_time.tzinfo is None


def test_bad_rows_are_reported_by_line_and_skipped():
    bad = [
        row(login_time="yesterday"), row(logout_time="2026-09-01 09:00"), row(failed_attempts="-1"),
        row(data_mb="nan"), row(data_mb="inf"), row(user_id=""), row(files_accessed="1.5"),
        row(user_id="x" * 500), "u1,too,short",
    ]
    got = parse(*[row() for _ in range(60)], *bad)
    assert len(got.sessions) == 60 and got.skipped == len(bad)
    assert [e["line"] for e in got.errors] == list(range(62, 62 + len(bad)))


@pytest.mark.parametrize("content, words", [
    (b"", "empty"),
    (HEADER.encode(), "no data"),
    (b"user_id,login_time\nu1,2026-10-01", "missing columns"),
    (b"\x89PNG\r\n\x1a\n\x00\x00", "text"),
    (b"\xff\xfe\xfa", "text"),
    ("\n".join([HEADER, *[row()] * 25, row(device='"' + "a" * 200_000 + '"')]).encode(), "read"),
    ("\n".join([HEADER + ",user", *[row() + ",u2"] * 25]).encode(), "more than once"),
    ("\n".join([HEADER, *[row()] * 10, *[row(data_mb="x")] * 5]).encode(), "too many bad rows"),
    ("\n".join([HEADER, *[row()] * 3]).encode(), "at least"),
])
def test_hostile_files_are_rejected_and_change_nothing(client, content, words):
    assert words in rejected(client, content).lower()


def test_size_and_row_limits(client, monkeypatch):
    monkeypatch.setattr(csv_import, "MAX_BYTES", 1000)
    assert "20 mb" in rejected(client, to_csv(generate_dataset(seed=1, n_users=1).sessions)).lower()
    monkeypatch.undo()
    monkeypatch.setattr(csv_import, "MAX_ROWS", 30)
    assert "rows" in rejected(client, "\n".join([HEADER, *[row()] * 31]).encode()).lower()


def test_unlabelled_upload_keeps_the_forest_and_claims_no_accuracy(client, sample, bundle):
    body = upload(client, to_csv(sample.sessions, labels=False)).json()
    assert body["rows_imported"] == len(sample.sessions) and not body["forest_retrained"]
    health = get(client, "/api/health")["dataset"]
    assert health["kind"] == "upload" and health["name"] == "logs.csv"
    assert get(client, "/api/summary")["total"] == len(sample.sessions)
    metrics = get(client, "/api/metrics")
    assert metrics["accuracy_available"] is False and "per_class" not in metrics

    # Baselines and Isolation Forest are the upload's own; the Random Forest is the demo one.
    engine = client.app.state.engine
    assert set(engine.bundle.baselines.users) == {u.user_id for u in sample.users}
    features = engine.entries[max(engine.entries)].scored.features.reshape(1, -1)
    assert (engine.bundle.forest.predict_proba(features) == bundle.forest.predict_proba(features)).all()
    assert engine.live_event() is None, "the live stream pauses on uploads"

    event = get(client, "/api/events", severity="High", limit=1)["items"][0]
    detail = get(client, f"/api/events/{event['id']}")
    assert detail["score"] == event["score"]
    assert simulate(client, sample.users[0].user_id, "brute_force")["score"] > 0


def test_labelled_upload_retrains_and_reports_its_own_accuracy(client, sample):
    body = upload(client, to_csv(sample.sessions)).json()
    assert body["forest_retrained"], body
    metrics = get(client, "/api/metrics")
    assert metrics["accuracy_available"] and metrics["data"] == "upload"
    assert set(metrics["per_class"]) == {"Low", "Medium", "High"}
    assert metrics["leave_one_attack_out"] == {}


def test_too_few_labels_does_not_retrain(client, sample):
    few = [s for s in sample.sessions if s.risk_label == "Low"]
    body = upload(client, to_csv(few)).json()
    assert not body["forest_retrained"] and "30" in body["note"]


def test_unknown_cities_are_accepted_and_named(client, sample):
    body = upload(client, to_csv(sample.sessions, labels=False, location="Atlantis")).json()
    assert body["unknown_locations"] == ["Atlantis"]
    user = sample.users[0].user_id
    run = simulate(client, user, "typical")
    assert run["params"]["location"] == "Atlantis"
    assert simulate(client, user, "typical", location="Atlantis")["score"] == run["score"]
    assert simulate(client, user, "impossible_travel")["score"] >= run["score"]


def test_switching_back_and_forth_between_datasets(client, sample, dataset):
    demo = get(client, "/api/datasets")[0]
    before = get(client, "/api/events", limit=20)["items"]
    uploaded = upload(client, to_csv(sample.sessions, labels=False)).json()["dataset"]
    listed = get(client, "/api/datasets")
    assert [d["kind"] for d in listed] == ["synthetic", "upload"]
    assert [d["is_active"] for d in listed] == [False, True]
    assert client.post(f"/api/datasets/{demo['id']}/activate").status_code == 200
    assert get(client, "/api/events", limit=20)["items"] == before
    assert client.post(f"/api/datasets/{uploaded['id']}/activate").status_code == 200
    assert get(client, "/api/summary")["total"] == len(sample.sessions)
    assert client.post("/api/datasets/999/activate").status_code == 404


def test_only_the_latest_demo_data_is_listed(client, dataset):
    from app import db

    engine = client.app.state.engine
    newest = db.save_dataset(engine.conn, "Demo data", "synthetic", dataset.users, dataset.sessions)
    assert [d["id"] for d in get(client, "/api/datasets")] == [newest]


def test_template_can_be_uploaded_back(client):
    response = client.get("/api/datasets/template")
    assert response.status_code == 200 and "attachment" in response.headers["content-disposition"]
    got = csv_import.parse(response.content, minimum=1)
    assert got.sessions and got.errors == []


def test_other_websites_cannot_upload(client, sample):
    response = client.post("/api/datasets", files={"file": ("a.csv", to_csv(sample.sessions), "text/csv")},
                           headers={"Origin": "http://evil.example"})
    assert response.status_code == 403


def test_a_file_holding_only_a_byte_order_mark_is_empty(client):
    assert rejected(client, b"\xef\xbb\xbf") == "The file is empty"
