# Critical Rules
- NEVER hardcode fake ML scores or mock predictions. Every risk score on the dashboard must come from the real trained scikit-learn model via the FastAPI backend.
- ALWAYS verify before saying done:
  - Backend: run `pytest` (or a test script) to confirm the API returns valid JSON and real risk scores.
  - Frontend: run `npm run build` to confirm zero TypeScript or build errors.
- Keep responses concise. Whenever you finish a major milestone, update this CLAUDE.md with current status and any gotchas.

# Project: User Behavior Modeling System (UEBA)
- Stack: Python (FastAPI, scikit-learn, pandas) for ML backend + Next.js (Tailwind CSS) for dark-mode SOC dashboard.
- ML Approach: Isolation Forest (anomaly detection) + Random Forest (Low/Medium/High risk classification).
