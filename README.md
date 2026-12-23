# UEBA: User Behavior Modeling System

A small security-operations dashboard that learns what is normal for each user and scores
every login session from 0 to 100, with the reasons. FastAPI and scikit-learn do the
scoring; Next.js shows it. **All data is synthetic** (or a CSV you upload), and every score
on screen comes from the trained model. If the backend is down, the dashboard shows nothing.

## Architecture

```mermaid
flowchart LR
    subgraph data[Data]
        gen["Synthetic generator<br/>40 users, 90 days"]
        csv["CSV upload"]
    end
    db[("SQLite<br/>events, triage")]
    subgraph ml[ML core]
        base["Per-user baselines"]
        feat["features.extract<br/>13 features"]
        rf["Random Forest<br/>Low / Medium / High"]
        iso["Isolation Forest<br/>how unusual"]
        score["Score 0-100<br/>+ tuned cut-offs"]
        shap["SHAP reasons"]
    end
    api["FastAPI<br/>127.0.0.1:8000"]
    ui["Next.js dashboard<br/>localhost:3000"]
    sim["Attack simulator<br/>and live traffic"]

    gen --> db
    csv --> db
    db --> base --> feat
    db --> feat
    sim --> feat
    feat --> rf --> score
    feat --> iso --> score
    rf --> shap
    score --> api
    shap --> api
    api -- "REST + server-sent events" --> ui
    ui -- "triage, uploads, simulations" --> api
```

Training, the live feed, uploads and the simulator all build features with the same
function (`backend/app/features.py:extract`), so they cannot drift apart.

## ML design decisions

**Two models, one score.** `score = 70 × Random Forest risk + 30 × Isolation Forest percentile`.
The forest recognises patterns it was taught (risk = 0.5 × P(Medium) + P(High)). The Isolation
Forest, fitted on normal sessions only, measures how unusual a session is, including in ways
never labelled. A percentile of 0.90 or more adds an **Unseen Pattern** badge, which never
changes the score or severity.

**Time split, never shuffled.** A model that trains on tomorrow to judge today looks better
than it is.

| Days  | Used for                                          |
|-------|---------------------------------------------------|
| 0-29  | Per-user baselines                                |
| 30-59 | Training both forests                             |
| 60-74 | Tuning the Medium and Critical cut-offs           |
| 75-89 | Test: every headline number on the metrics page   |

**Tuned cut-offs.** Chosen for the best macro-F1 on validation days, searching 25-50 for
Medium and 55-80 for Critical. With the demo data: **Normal 0-49, Medium 50-78, Critical
79-100**, so a 46 is Normal. The dashboard reads these from the model and shows them under
each score and on Model Metrics.

**Leave one attack out.** To ask "what about an attack you never saw?", the Random Forest is
retrained without one attack type and tested on it (validation and test days).

| Held-out attack     | Still flagged | Still Critical |
|---------------------|---------------|----------------|
| Brute force         | 100%          | 57%            |
| Data exfiltration   | 100%          | 73%            |
| Impossible travel   | 100%          | 90%            |
| New device takeover | 100%          | 84%            |
| Off-hours insider   | 100%          | 22%            |

Unfamiliar attacks still surface, but several rank lower, off-hours insiders most of all.

**Device drift after 5 uses.** People get new laptops. A device becomes known after 5
sessions the model itself scored Low. It learns from verdicts, never from true labels, so
training fits once, replays history with those verdicts, then fits the served models. The
rest of each baseline stays frozen, so slow misbehaviour cannot redefine "normal".

**SHAP explanations.** Each event is explained on demand. The points shown (starting point +
each reason + Isolation Forest) add up to the score before rounding.

**Results on the synthetic test days** (801 sessions): Critical recall 98.6%, Critical
precision 85.0%, PR-AUC 0.981, 35 false alerts per 1,000 normal sessions. These describe
generated activity, not real-world accuracy.

## Setup

Needs Python 3.12 and Node.js 20.9 or newer. From the project folder in PowerShell:

```powershell
.\start.ps1
```

The first run creates the virtual environment, installs packages and trains the model. Then
open <http://localhost:3000> (use `localhost`, not `127.0.0.1`). Press Ctrl+C to stop.
After pulling new code, stop it and start it again: the backend does not reload itself.

| Task                     | Command                                         | Run from    |
|--------------------------|-------------------------------------------------|-------------|
| Retrain and print metrics | `.venv\Scripts\python train.py`                | `backend\`  |
| Backend tests            | `.venv\Scripts\python -m pytest -q`             | `backend\`  |
| Frontend build and lint  | `npm run build`, then `npm run lint`            | `frontend\` |

**Your own data:** the **+** button uploads a CSV (template in the same dialog; 20 MB or
50,000 rows at most). Baselines and the Isolation Forest are refitted from the file. The
Random Forest is retrained only if it holds at least 30 rows each of Low, Medium and High.

## Demo walkthrough (about 2½ minutes)

Before you start: run `.\start.ps1` and open **Live Alerts**. Exact scores vary a little as
live traffic arrives.

**0:00 · The problem (Live Alerts).**
> "Stolen passwords look like valid logins. So instead of asking whether the password was
> right, we ask whether this behaves like the same person."

Point at the stream, then pause it.

**0:20 · Reading a score.** Select a Normal row, ideally one with an Unseen Pattern badge.
> "Two models make one score out of 100. The cut-offs are tuned on held-out days, so
> anything under 50 is Normal. This badge means 'unusual, but not risky enough to alert'."

**0:40 · Why it fired.** Select **Critical** in the sidebar and open an alert.
> "Each alert shows this user's usual behaviour beside this session, and SHAP shows how
> many points each reason added."

**1:00 · Attack it live (Attack Simulator).** Choose `a.sharma`.
1. **Typical session**: a very low score.
2. **Impossible travel**: about 99, a far-away login an hour after the last logout.
3. Drag **Hours since last logout** to 24 or more: the reason changes to "plausible".
   > "Travel is no longer impossible, but the new city and network still give it away."
4. **Data exfiltration**: about 80, driven by sensitive files.
5. **Add to live feed**, then **View alert**, then **Escalate**.

**1:50 · What "normal" means (User Baselines).** Open `a.sharma`.
> "Hours, devices, places and volumes are learned per user. A new device is trusted only
> after five unflagged uses."

**2:10 · Honesty (Model Metrics).**
> "Split by time, tested on days the model never saw. We also remove one attack type and
> retrain: all are still flagged, though some drop from Critical to Medium. And this is
> synthetic data, so treat these as a check on the method, not a promise about your network."

## Limits

- Synthetic data only; nothing here has been validated on real logs.
- No user accounts. The API listens on your own machine only and must not be exposed.
- **Lock user** and the other triage actions are recorded in this app; no real account changes.
- Uploaded files stay on your machine.

## License

[MIT](LICENSE)
