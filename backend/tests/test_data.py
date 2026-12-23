from collections import Counter

from app import db
from app.generator import ATTACKS, generate_dataset


def rows(dataset, **match):
    return [s for s in dataset.sessions if all(getattr(s, k) == v for k, v in match.items())]


def test_same_seed_gives_same_data():
    a = generate_dataset(seed=7, n_users=6)
    b = generate_dataset(seed=7, n_users=6)
    assert a.sessions == b.sessions
    assert generate_dataset(seed=8, n_users=6).sessions != a.sessions


def test_default_size_and_class_mix():
    ds = generate_dataset(seed=42)
    assert len(ds.users) == 40
    assert 4000 <= len(ds.sessions) <= 6000
    share = {k: v / len(ds.sessions) for k, v in Counter(s.risk_label for s in ds.sessions).items()}
    assert share["Low"] > 0.85
    assert 0.02 <= share["High"] <= 0.07
    assert 0.03 <= share["Medium"] <= 0.09


def test_sessions_are_sorted_and_well_formed():
    ds = generate_dataset(seed=1, n_users=6)
    times = [s.login_time for s in ds.sessions]
    assert times == sorted(times)
    assert all(s.logout_time > s.login_time for s in ds.sessions)
    assert all(s.failed_attempts >= 0 and s.files_accessed >= 0 and s.data_mb >= 0 for s in ds.sessions)
    assert (times[-1] - times[0]).days >= 85


def test_attacks_start_after_the_baseline_period():
    ds = generate_dataset(seed=3, n_users=20)
    for s in ds.sessions:
        if s.risk_label != "Low":
            assert (s.login_time.date() - ds.start_date).days >= 30
    assert {s.scenario for s in rows(ds, risk_label="High")} == set(ATTACKS)


def test_classes_overlap_on_purpose():
    ds = generate_dataset(seed=42)
    home = {u.user_id: u for u in ds.users}
    low = rows(ds, risk_label="Low")
    # Benign events that look odd
    assert any(s.location != home[s.user_id].home_city for s in low)
    assert any(s.device not in home[s.user_id].devices for s in low)
    assert any(s.failed_attempts >= 2 for s in low)
    # Attacks and breaches that look ordinary on some signal
    assert any(s.failed_attempts == 0 for s in rows(ds, risk_label="High"))
    assert any(s.device in home[s.user_id].devices for s in rows(ds, risk_label="High"))
    assert any(s.location == home[s.user_id].home_city for s in rows(ds, risk_label="Medium"))


def test_database_round_trip(tmp_path):
    ds = generate_dataset(seed=5, n_users=4)
    conn = db.connect(tmp_path / "t.db")
    dataset_id = db.save_dataset(conn, "demo", "synthetic", ds.users, ds.sessions)
    assert db.active_dataset_id(conn) == dataset_id
    assert db.load_sessions(conn, dataset_id) == ds.sessions
    assert db.load_users(conn, dataset_id) == ds.users
