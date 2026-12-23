# Critical Rules
- NEVER hardcode fake ML scores or mock predictions. Every risk score on the dashboard must come from the real trained scikit-learn model via the FastAPI backend.
- ALWAYS verify before saying done:
  - Backend: run `pytest` (or a test script) to confirm the API returns valid JSON and real risk scores.
  - Frontend: run `npm run build` to confirm zero TypeScript or build errors.
- Keep responses concise. Whenever you finish a major milestone, update this CLAUDE.md with current status and any gotchas.

# Project: User Behavior Modeling System (UEBA)
- Stack: Python (FastAPI, scikit-learn, pandas) for ML backend + Next.js (Tailwind CSS) for dark-mode SOC dashboard.
- ML Approach: Isolation Forest (anomaly detection) + Random Forest (Low/Medium/High risk classification).

# Status (2026-12-23)
- Done: M1 setup, M2 synthetic data + SQLite, M3 ML core. **Stopped here at the user's request; M4-M8 need their go-ahead.**
- Plan (approved): `C:\Users\parin\.claude\plans\build-a-full-stack-user-bubbly-moth-of-717748c1-49e9-447e-a009-c544ea5d6499.md`
- Next: M4 API, M5 CSV upload, M6 UI shell + Live Alerts, M7 other views, M8 demo polish.
- M4 done: REST API, SSE live stream, triage, device memory persisted.
- M3 follow-up done: baselines learn new devices. Stopped again for the user to check the numbers.

# Commands
- Train + metrics: `backend\.venv\Scripts\python backend\train.py` (~3s, writes `backend\data\`)
- Tests (run from `backend\`): `.venv\Scripts\python -m pytest -q`
- Frontend: `npm run build` and `npm run lint` in `frontend\`
- Run both: `.\start.ps1`

# Decisions that shape the code
- Score = 70 x (0.5 P(Med) + P(High)) + 30 x isolation percentile. Thresholds are tuned on validation days (currently 50/79).
- "Unseen Pattern" badge at isolation percentile >= 0.90; never changes score or severity; counts as an anomaly in the UI.
- RF 120 trees (max 150), depth 10, `n_jobs=1` after fit. SHAP explains one event at a time (~23ms score + explain).
- Days 0-29 baselines, 30-59 train, 60-74 validation, 75+ test.
- `app/features.py:extract` is the only feature code; live and simulator paths must use it.

# Gotchas
- Injected attacks must take over a routine session slot, otherwise session length / login gap leak the label (test guards this).
- Baselines are frozen except devices: `DeviceMemory` treats a device as known after 5 sessions scored Low. It uses model verdicts, never labels, so `train` fits twice (first pass supplies verdicts). **M4 must call `bundle.devices.observe(session, suspicious=level != 'Low')` for each live event, in time order** (not for simulator previews), and persist that state.
- Test-day results: High 68/69 Critical, false alerts 35/1000, badge 12% of normal, 23ms score+explain.
- `joblib.load` can execute code: only load models this app wrote.
- Frontend is Next 16 with `cacheComponents` on: read `frontend/node_modules/next/dist/docs/` before writing UI code.
- The reference image is `ui-reference.png.png` (double extension).
- Metrics are on synthetic data; say so wherever they're shown.
