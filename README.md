# MindForge — Chat + Mini AI Agent

MindForge is a beginner-friendly AI workspace with two modes:

- **Chat:** the existing authenticated Gemini chat, conversation history, and user-approved memory.
- **Mini AI Agent:** a single Gemini-powered task router that chooses one of three safe tools: calculator, text summarizer, or current date/time.

The mini agent records each run, its plan, step, and tool invocation in the existing Django database. It does not run arbitrary Python, shell commands, browser actions, or external changes.

## Technology

- Frontend: React, TypeScript, Vite, CSS
- Backend: Python, Django, Django REST Framework
- Database: SQLite
- AI provider: Google Gemini (`google-genai`)
- Authentication: Django session cookies and CSRF protection

## Requirements

- Python 3.10 or newer
- Node.js 20 or newer and npm
- A Google Gemini API key for AI chat and agent task routing

## 1. Backend setup (Windows PowerShell)

```powershell
Set-Location D:\DCL\MindForge\backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `backend/.env` and set:

```dotenv
DJANGO_SECRET_KEY=replace-with-a-long-random-secret
DJANGO_DEBUG=true
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-2.0-flash
DJANGO_TIME_ZONE=Asia/Kolkata
```

Keep `.env` private. Never commit your Gemini API key. For deployment, use a strong secret, set `DJANGO_DEBUG=false`, and configure `ALLOWED_HOSTS`, HTTPS, cookies, and CORS for your actual domain.

Apply database migrations and start Django:

```powershell
python manage.py migrate
python manage.py check
python manage.py test
python manage.py runserver 127.0.0.1:8000
```

Backend health endpoint: `http://127.0.0.1:8000/api/`

## 2. Frontend setup (second PowerShell terminal)

```powershell
Set-Location D:\DCL\MindForge\frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## 3. Use the mini agent

1. Register or sign in.
2. Select **Mini AI Agent** in the left sidebar or use the Agent button in the top bar.
3. Enter a task, for example:
   - `Calculate (125 * 8) / 4`
   - `Summarize this text: ...`
   - `What is the current date and time?`
4. Select **Run agent**. MindForge asks Gemini to choose a registered tool, validates the tool and arguments, executes that tool on the server, and displays the result.

The current date/time tool uses `DJANGO_TIME_ZONE` (default `Asia/Kolkata`).

## Agent API

`POST /api/agent/execute/` (authenticated session + CSRF)

Request:

```json
{"task":"Calculate (125 * 8) / 4"}
```

Success response includes `run_id`, `status`, `tool`, `tool_label`, and `result`. Agent history can also be inspected through the existing `GET /api/agent-runs/` and `GET /api/agent-runs/<id>/` endpoints.

## Safety boundaries

- Gemini chooses only from a fixed server-side allowlist.
- Calculator uses a restricted arithmetic AST; it does not use `eval` or execute Python code.
- Summarizer accepts text only and has a 12,000-character input limit.
- Tool calls and run records are persisted per authenticated user.
- Tool arguments are not returned in run-detail API responses.
- No arbitrary shell, Python, file-system, network, or browser tool is exposed.
- The mini agent makes a synchronous request, so very long tasks are not suitable for this first version.

## Troubleshooting

- **Gemini not configured:** check that `GEMINI_API_KEY` is set in `backend/.env`, then restart Django.
- **403/CSRF error:** sign out and sign in again; access the frontend through `http://localhost:5173`.
- **Cannot connect:** keep Django and Vite running in separate terminals.
- **Database changes:** run `python manage.py migrate` from the `backend` directory.

See `backend/README.md` for backend-specific notes.
