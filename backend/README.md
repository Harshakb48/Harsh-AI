# MindForge Backend

Django REST Framework API for authenticated chat, approved memory, and the Mini AI Agent.

## Setup (Windows PowerShell)

```powershell
Set-Location D:\DCL\MindForge\backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` in `.env`. Keep the file private. Then:

```powershell
python manage.py migrate
python manage.py check
python manage.py test
python manage.py runserver 127.0.0.1:8000
```

## Main endpoints

- `GET /api/` — health check
- `POST /api/chat/` — existing Gemini chat
- `GET /api/agents/` — available agent profile metadata
- `POST /api/agent/execute/` — run one safe mini-agent task
- `GET /api/agent-runs/` — current user's agent runs
- `GET /api/agent-runs/<id>/` — current user's run details
- `/api/auth/*` — registration, login, logout, current user, CSRF
- `/api/conversations/*` — authenticated chat history
- `/api/memory/*` — memory settings and user-approved memories

All application endpoints require authentication except the health check and authentication bootstrap routes. Session-authenticated write requests require CSRF.

## Mini agent flow

1. Validate the task.
2. Create a user-owned `AgentRun` record.
3. Ask Gemini to select one registered tool using a strict JSON contract.
4. Validate the selected tool and exact argument shape.
5. Execute only the registered implementation in `agents/tools.py`.
6. Persist the step and tool invocation, then return the result.

Registered tools: `calculator`, `summarizer`, and `datetime`. Calculator never uses `eval`; it evaluates only a small allowlist of arithmetic AST nodes. The task is limited to 12,000 characters. The request is synchronous in this initial release.

## Tests

```powershell
python manage.py test
```

The mini-agent endpoint tests mock the Gemini-backed task router; they do not require a live API key. Existing chat and memory tests are retained.
