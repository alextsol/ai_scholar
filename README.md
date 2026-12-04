# AI Scholar

Flask app for searching academic papers across arXiv, CrossRef, CORE, OpenAlex and Semantic Scholar, with optional AI re-ranking (free OpenRouter and Gemini models only).

## Features
- Single-source or aggregate search (providers queried in parallel, results cached 30 min)
- Ranking: AI, citations, or none, with automatic fallback when AI is unavailable
- Personal library of saved papers; CSV and BibTeX export
- Search history, user accounts, password reset by email
- Admin statistics page (`/admin`)
- CSRF protection and rate limiting

## Run locally
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
create .env   # see Configuration below
python main.py
```
Tests: `pip install -r requirements-dev.txt` then `python -m pytest tests -q`.

## Configuration (.env)
| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Required in production |
| `FLASK_DEBUG` | `false` in production |
| `DATABASE_URL` / `DEV_DATABASE_URL` | Database (SQLite by default) |
| `SEMANTIC_SCHOLAR_API_KEY`, `CORE_API_KEY` | Provider keys |
| `OPENROUTER_API_KEY`, `GOOGLE_API_KEY...` | Free AI models |
| `CONTACT_EMAIL` | Sent to CrossRef/OpenAlex polite pools |
| `ADMIN_USERNAMES` | Comma-separated usernames allowed to open `/admin` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Password-reset email (without them the link is only logged) |
| `RATELIMIT_STORAGE_URI` | e.g. `redis://...` to share limits across workers (default in-memory) |

Result and rate-limit caches are in-memory and reset on restart.

## Deploy
- **PythonAnywhere (free):** clone the repo, create a virtualenv, point the WSGI file at `from wsgi import app as application`, create `.env`, reload.
- **Render:** `render.yaml` is included (gunicorn `wsgi:app`).

More notes: `docs/`.
