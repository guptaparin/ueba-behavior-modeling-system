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
- Done: M1-M7, and M8 demo polish (Sonnet audit fixes, score bands in the UI, README with demo script). 87 backend tests pass; build and lint clean; thresholds, stream, simulator save and metrics checked in the browser.
- Not checked in the browser: the new retry buttons.
- Plan (approved): `~\.claude\plans\build-a-full-stack-user-bubbly-moth-of-717748c1-49e9-447e-a009-c544ea5d6499.md`
- All planned milestones are done.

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

# API notes for the frontend (`app/routes.py`)
- Feed items are flat; `GET /api/events/{id}` adds `comparison`, `explanation`, `history`. `anomaly` already covers the badge.
- `GET /api/stream` sends one feed item per `data:` line every ~4s while connected; pause = close the EventSource. Uploaded datasets send none.
- `POST /api/simulator/run` takes `{user_id, preset, params, save}` and returns the resolved `params` for the sliders. Send `travel_gap_hours: null` (or just `hour`) to drop the travel gap.
- Metrics: check `accuracy_available`; unlabelled uploads have only `reason`. PR-AUC and rates can be null.
- `GET /api/stream` writes events, so it refuses foreign origins. Per-class metrics are null when a class has no test rows.
- Rejected upload: 422 with `detail.message` and `detail.errors[{line, error}]`.
- Backend accepts only hosts 127.0.0.1/localhost, and writes only from origin http://localhost:3000. Open the UI at `localhost:3000`, not `127.0.0.1:3000`.

# Gotchas
- Injected attacks must take over a routine session slot, otherwise session length / login gap leak the label (test guards this).
- Baselines are frozen except devices: `DeviceMemory` treats a device as known after 5 sessions scored Low. It uses model verdicts, never labels, so training fits twice. Live and saved-simulator events store their verdict (`live_events` table), replayed on load; previews never count.
- Test-day results: High 68/69 Critical, false alerts 35/1000, badge 12% of normal, 23ms score+explain.
- The backend has no auto-reload: after backend changes, restart it, or a newer UI meets an older API.
- `joblib.load` can execute code: only load models this app wrote (uploads are CSV only).
- Frontend is Next 16 with `cacheComponents` on: read `frontend/node_modules/next/dist/docs/` before writing UI code.
- The reference image `ui-reference.png.png` (double extension) is local only, never commit it.
- All scores are recomputed from the active model on load; none are stored. Uploads save `data/model-<id>.joblib`.
- `train.py` adds a new demo dataset each run; only the newest is listed. Old rows stay in `ueba.db`.
- Live events come from each user's own past login times; picking arbitrary times flags half of them.
- Metrics are on synthetic data; say so wherever they're shown.

# Frontend
- Severity cut-offs come from the model: `thresholds` on scored events and `/api/metrics`. Never hardcode them.
- One client page (`components/shell/Dashboard.tsx`); views are state, not routes. Shapes in `lib/types.ts`.
- No cached or sample scores: a failed `/health` poll (5s) replaces the whole UI with the offline screen.
- A dataset switch remounts the workspace (`key={dataset.id}`); the upload dialog sits outside it so its report survives.
- Sidebar and pills share one filter. "Normal" = not an anomaly (Low and no badge), so sidebar counts don't sum to All.
- The stream runs only while Live Alerts is open, so no new events arrive on other views.
- Engine endpoints must check `bundle` under `engine.lock`: it is None for a moment during a dataset switch.
- Browser testing writes to `backend\data` (triage, live events, uploads): back it up first and restore after.
