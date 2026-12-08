# RepoShip

RepoShip takes a public GitHub repository URL and tries to containerize it without human help. It clones the repo, detects the stack, asks a Groq-hosted LLM to write a Dockerfile, builds it with the local Docker daemon, and if the build fails it feeds the error back to the LLM and retries. A successful build is followed by a short smoke test and an optional Trivy vulnerability scan. A React dashboard shows the live log, every attempt, the final Dockerfile and a ready-to-paste `docker run` command.

## What it does

- **Stack detection** from manifest files and file extensions: Python, Node.js, Go, Rust, Java, Ruby, PHP, .NET, C/C++ and static sites, with a `generic` fallback so unknown stacks are still attempted.
- **Dockerfile generation** through the Groq chat API in JSON mode. The system prompt asks for a pinned slim/alpine base image, dependency-first layer ordering, a non-root user and an `EXPOSE`d port.
- **Build and repair loop**: up to 3 attempts. On a failed `docker build`, the last 40 lines of build output go back to the LLM together with the previous Dockerfile.
- **Smoke test**: runs the built image detached for 6 seconds, records whether the container is still running and its last 10 log lines, then removes the container. The result is informational and never fails the job.
- **Security scan**: if `trivy` is on the host PATH, counts HIGH and CRITICAL findings for the image. Otherwise the job reports "scanner not installed".
- **Dashboard**: job status, per-attempt Dockerfiles and error tails, image size, build time, a copyable `docker run` command (port taken from the Dockerfile's `EXPOSE`), and a button that removes the job's containers and image.

## How it works

```
POST /api/jobs {repo_url}
   |
   v
1. Validate URL (https://github.com/<owner>/<repo> only), create Job row, start a background thread
2. git clone --depth 1 into workspace/<job id>/repo   (60 s timeout, 300 MB limit)
3. Detect stack; rename any existing Dockerfile to Dockerfile.original
4. Build LLM context: file tree (depth 3, 150 entries) + manifests, README and
   entry files (3,000 chars each, 12,000 chars total)
5. Loop, max 3 attempts:
      attempt 1  -> LLM generates a Dockerfile
      attempt 2+ -> LLM fixes the previous Dockerfile using the build error tail
      docker build via docker-py (10 min timeout), log lines streamed into the Job row
6. On success: image size, smoke test, Trivy scan
7. Workspace directory is deleted; the image stays until removed from the dashboard
```

Jobs and attempts are stored in SQLite. The frontend polls `GET /api/jobs/{id}` every 2 seconds to show progress. Images are tagged `reposhipp/<job id>`.

## Tech stack

| Layer | Technologies |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy 2, SQLite, Pydantic v2 / pydantic-settings, docker-py (Docker SDK for Python) |
| LLM | Groq SDK, default model `openai/gpt-oss-120b` (configurable) |
| Frontend | React 18, Vite, plain CSS, no UI library |
| Tests | pytest with mocked LLM and builder |
| Scanner | Trivy (optional, host binary) |

## Project structure

```
backend/
  app/
    main.py            FastAPI app, table creation, stale-job recovery on startup
    routes.py          /api endpoints
    config.py          settings (env / backend/.env)
    db.py, models.py, schemas.py
    agent/
      scanner.py       URL validation, clone, stack detection, LLM context
      llm.py           Groq calls, JSON parsing, Dockerfile validation
      builder.py       docker build with streamed logs
      checks.py        smoke test, Trivy scan
      pipeline.py      orchestrates one job end to end
  tests/               scanner, LLM and pipeline tests
  requirements.txt
  .env.example
frontend/
  src/App.jsx          the whole dashboard
  src/App.css, index.css, main.jsx
```

## Running it

Prerequisites: Docker running locally, Python 3.10+, Node.js 18+, Git on PATH, a Groq API key. Trivy is optional.

### Backend

```bash
git clone https://github.com/Naman-r2/RepoShip.git
cd RepoShip/backend

python -m venv venv
# Windows PowerShell: .\venv\Scripts\Activate.ps1
# macOS / Linux:      source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env        # then set GROQ_API_KEY in backend/.env

uvicorn app.main:app --reload --reload-dir app --port 8000
```

Health check: `http://localhost:8000/api/health`. Swagger UI: `http://localhost:8000/docs`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### Tests

The tests mock the LLM and the Docker build, so they need neither Docker nor network access.

```bash
cd backend
python -m pytest tests -v
```

## Environment variables

Backend, read from the environment or `backend/.env`:

| Variable | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | yes | Groq API key |
| `GROQ_MODEL` | no | Groq chat model; must support JSON response format. Default `openai/gpt-oss-120b` |
| `DATABASE_URL` | no | SQLAlchemy URL. Default: SQLite file `backend/repoship.db` |
| `WORKSPACE_DIR` | no | Where repos are cloned. Default: `workspace/` in the project root |
| `CORS_ORIGINS` | no | JSON list of allowed origins. Default: the Vite dev server on port 5173 |

`.env.example` also lists `PORT` and `HOST`; the application does not read them. Set host and port on the `uvicorn` command line.

Frontend:

| Variable | Purpose |
|---|---|
| `VITE_API_URL` | Backend base URL. Default `http://localhost:8000` |

## API

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/jobs` | Start a job. Body: `{"repo_url": "https://github.com/owner/repo"}` |
| `GET` | `/api/jobs` | 50 most recent jobs, newest first |
| `GET` | `/api/jobs/{id}` | One job with its attempts and log |
| `DELETE` | `/api/jobs/{id}/container` | Stop and remove the job's containers and delete its image |

## Limitations

- **It builds and runs untrusted code.** `docker build` and the smoke test execute whatever the target repository contains, on your Docker daemon. The API has no authentication. Run it locally, against repositories you trust.
- Only public `https://github.com/<owner>/<repo>` URLs are accepted. No branch, subdirectory or private-repo support.
- A successful build means the image built, not that the app works. The smoke test only checks whether the container stays up for 6 seconds; it does not send requests to it.
- Each job runs in its own thread inside the API process. There is no queue or concurrency limit, and a job that is running when the backend restarts is marked failed.
- The log view is polling, not a stream.
- Built images accumulate on the host until removed with the dashboard's cleanup button or `docker rmi`.
