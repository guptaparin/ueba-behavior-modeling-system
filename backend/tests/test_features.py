from dataclasses import replace
from datetime import datetime, timedelta

import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from app.baselines import DeviceMemory, baselines_for, fit_baselines
from app.features import FEATURE_NAMES, extract, feature_rows, previous_sessions
from app.generator import BASELINE_DAYS, START_DATE, generate_dataset
from app.records import Session


def make(user_id="u1", when=datetime(2026, 10, 1, 9), **over):
    values = dict(
        user_id=user_id, login_time=when, logout_time=when + timedelta(hours=4), ip_address="10.1.1.5",
        location="Mumbai", latitude=19.076, longitude=72.877, device="LT-1", failed_attempts=0,
        files_accessed=40, data_mb=300.0, sensitive_files=0,
    )
    values.update(over)
    return Session(**values)


def history(user_id, hour, count=20, **over):
    return [make(user_id, datetime(2026, 9, 1, hour) + timedelta(days=i), **over) for i in range(count)]


def features(session, baseline, previous=None):
    return dict(zip(FEATURE_NAMES, extract(session, baseline, previous)))


def test_baseline_learns_the_users_habits():
    base = fit_baselines(history("u1", 9)).for_user("u1")
    assert base.session_count == 20 and not base.limited_history
    assert base.devices == {"LT-1"} and base.ip_prefixes == {"10.1.1"} and base.locations == {"Mumbai"}
    assert round(base.login_from) == 9 and round(base.login_to) == 9


def test_night_shift_hours_wrap_around_midnight():
    sessions = history("n", 23, 10) + history("n", 1, 10)
    base = fit_baselines(sessions).for_user("n")
    assert features(make("n", datetime(2026, 10, 1, 0, 0)), base)["login_hour_dev"] <= 1.0
    assert features(make("n", datetime(2026, 10, 1, 12, 0)), base)["login_hour_dev"] > 9


def test_the_same_login_is_judged_against_each_users_own_baseline():
    baselines = fit_baselines(history("day", 9) + history("night", 3))
    at_3am = datetime(2026, 10, 1, 3)
    day = features(make("day", at_3am), baselines.for_user("day"))
    night = features(make("night", at_3am), baselines.for_user("night"))
    assert night["login_hour_dev"] == 0
    assert day["login_hour_dev"] >= 5


def test_new_device_ip_and_location_are_flagged():
    base = fit_baselines(history("u1", 9)).for_user("u1")
    odd = make(device="WIN-9", ip_address="80.2.3.4", location="Tokyo", latitude=35.676, longitude=139.65)
    got = features(odd, base)
    assert got["new_device"] == got["new_ip_range"] == got["new_location"] == 1
    assert got["distance_km"] > 8
    known = features(make(), base)
    assert known["new_device"] == known["new_ip_range"] == known["new_location"] == known["distance_km"] == 0


def test_travel_speed_needs_a_previous_session():
    base = fit_baselines(history("u1", 9)).for_user("u1")
    tokyo = make(when=datetime(2026, 10, 1, 14), location="Tokyo", latitude=35.676, longitude=139.65)
    assert features(tokyo, base)["travel_speed_kmh"] == 0
    assert features(tokyo, base, previous=make())["travel_speed_kmh"] > np.log1p(1000)


def test_unknown_coordinates_skip_distance_features():
    base = fit_baselines(history("u1", 9)).for_user("u1")
    nowhere = make(location="Atlantis", latitude=None, longitude=None)
    got = features(nowhere, base, previous=make())
    assert got["distance_km"] == got["travel_speed_kmh"] == 0 and got["new_location"] == 1


def test_short_history_falls_back_to_the_population():
    baselines = fit_baselines(history("u1", 9, files_accessed=40) + history("new", 15, 3, files_accessed=4000))
    short = baselines.for_user("new")
    assert short.limited_history and short.files.median < 100
    assert short.devices == {"LT-1"}
    assert baselines.for_user("never-seen").limited_history


def test_baselines_ignore_everything_after_the_baseline_period(dataset):
    built = baselines_for(dataset)
    for user in dataset.users:
        early = [s for s in dataset.sessions
                 if s.user_id == user.user_id and (s.login_time.date() - START_DATE).days < BASELINE_DAYS]
        assert built.for_user(user.user_id).session_count == len(early)


def test_batch_and_single_event_features_are_identical(dataset):
    baselines = baselines_for(dataset)
    matrix = feature_rows(dataset.sessions, baselines)
    previous = previous_sessions(dataset.sessions)
    for i in range(0, len(dataset.sessions), 97):
        s = dataset.sessions[i]
        live = extract(s, baselines.for_user(s.user_id), previous[i])
        np.testing.assert_allclose(matrix[i], live)


@pytest.mark.parametrize("feature", ["duration_dev", "days_since_login"])
def test_how_sessions_were_generated_does_not_give_away_the_label(feature):
    """Session length and login gap are side effects of injection, not attack signals."""
    ds = generate_dataset(seed=42)
    matrix = feature_rows(ds.sessions, baselines_for(ds))
    later = np.array([(s.login_time.date() - ds.start_date).days >= BASELINE_DAYS for s in ds.sessions])
    risky = np.array([s.risk_label != "Low" for s in ds.sessions])
    auc = roc_auc_score(risky[later], matrix[later, FEATURE_NAMES.index(feature)])
    assert 0.35 <= auc <= 0.65, f"{feature} alone separates the classes (AUC {auc:.2f})"


def test_previous_session_is_the_same_users_last_one():
    a1, b1, a2 = make("a"), make("b"), replace(make("a"), login_time=datetime(2026, 10, 2, 9))
    assert previous_sessions([a1, b1, a2]) == [None, None, a1]


def use(memory, day, suspicious=False, device="NEW-1", user="u1"):
    memory.observe(make(user, datetime(2026, 10, day, 9), device=device), suspicious)


def test_a_device_becomes_known_after_five_clean_uses():
    base = fit_baselines(history("u1", 9)).for_user("u1")
    memory = DeviceMemory()
    for day in range(1, 5):
        use(memory, day)
    sixth = make(when=datetime(2026, 10, 9, 9), device="NEW-1")
    assert dict(zip(FEATURE_NAMES, extract(sixth, base, None, memory)))["new_device"] == 1
    use(memory, 5)
    assert dict(zip(FEATURE_NAMES, extract(sixth, base, None, memory)))["new_device"] == 0


def test_suspicious_uses_never_make_a_device_known():
    memory = DeviceMemory()
    for day in range(1, 20):
        use(memory, day, suspicious=True)
    assert not memory.knows("u1", "NEW-1", datetime(2026, 11, 1))


def test_a_learned_device_is_not_known_before_it_was_learned_or_to_other_users():
    memory = DeviceMemory()
    for day in range(1, 6):
        use(memory, day)
    assert memory.knows("u1", "NEW-1", datetime(2026, 10, 6))
    assert not memory.knows("u1", "NEW-1", datetime(2026, 10, 5, 9))
    assert not memory.knows("u2", "NEW-1", datetime(2026, 10, 6))


def test_a_very_long_history_keeps_a_bounded_sample_of_login_hours():
    sessions = history("u1", 9, 1500) + history("u1", 21, 1500)
    hours = fit_baselines(sessions).for_user("u1").login_hours
    assert len(hours) <= 500
    assert (hours == 9).sum() == (hours == 21).sum()
