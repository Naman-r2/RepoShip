# RepoShip ⚡

> **Autonomous AI-Powered Docker Engine** — Paste any public GitHub repository URL, and watch an AI agent detect the stack, write a production Dockerfile, build it locally with Docker, self-heal compile errors, run detached smoke tests, perform Trivy security scans, and provide ready-to-run terminal commands.

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18+-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-Engine%20SDK-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![Groq](https://img.shields.io/badge/LLM-Groq%20Cloud-F05A28)](https://groq.com/)
[![Trivy](https://img.shields.io/badge/Security-Trivy-1904DA)](https://trivy.dev/)
[![Tests](https://img.shields.io/badge/Tests-19%20Passing-brightgreen)](https://docs.pytest.org/)

---

## 🚀 Features

- **Multi-Stack Auto Detection**: Automatically detects Python, Node.js, Go, Rust, Java, Ruby, PHP, .NET, C/C++, and Static Web applications.
- **AI-Powered Dockerfile Generation**: Prompts ultra-fast Groq LLMs (`openai/gpt-oss-120b`, `llama-3.3-70b`, `qwen`, etc.) to write production-grade Dockerfiles with pinned slim/alpine bases, non-root users, layer caching, and exposed ports.
- **Autonomous Self-Healing Build Loop**: If `docker build` fails (e.g. missing native compilation headers like `gcc` or `libpq-dev`), RepoShip captures the exact 40-line build error tail, feeds it back to the LLM, and repairs the Dockerfile automatically (up to 3 attempts).
- **Detached Smoke Testing**: Starts the newly built container for 6 seconds, checks whether it stays alive or exits, and logs the first 10 lines of container output without failing the build.
- **Automated Security Scanning**: Automatically executes host `trivy` scans to report High and Critical CVE vulnerability counts directly in the dashboard.
- **Direct Terminal Run Command**: Generates ready-to-paste `docker run -d -p <host>:<port>` (for web apps) or interactive `docker run -rm -it` (for CLI apps) commands with a one-click copy button.
- **In-App Container & Image Teardown**: Includes a one-click button to stop running containers and purge the Docker image directly from the browser to reclaim disk space.
- **Real-Time Streaming Terminal**: Clean, dark-mode terminal log streaming (polling every 2 seconds) showing Git cloning, layer-by-layer Docker builds, and verification diagnostics.

---

## 🏛️ Architecture Flow

```
User enters GitHub URL (https://github.com/owner/repo)
   │
   ▼
1. Scanner & Git Clone
   ├── Strict URL validation
   ├── Shallow clone (--depth 1, max 300MB)
   └── Stack detection (manifests & entry point heuristic)
   │
   ▼
2. Context Aggregation
   ├── File tree (max depth 3, max 150 entries)
   └── Key manifests & entry points (README, requirements, package.json, main files)
   │
   ▼
3. Autonomous Build & Self-Healing Loop (Max 3 attempts)
   ├── Groq LLM generates Dockerfile (JSON mode, timeout protected)
   ├── Streamed `docker build` via docker-py
   ├── On Failure ──▶ Extract last 40 lines of error ──▶ Groq fixes Dockerfile ──▶ Retry
   └── On Success ──▶ Proceed to verification
   │
   ▼
4. Verification & Diagnostics
   ├── Detached Container Smoke Test (6 seconds runtime inspection)
   ├── Trivy Vulnerability Scan (Critical & High CVEs)
   └── Calculate Image Size (MB) and total build seconds
   │
   ▼
5. Live React Dashboard
   ├── Status & attempt history badges (Building... / Succeeded / Failed)
   ├── Generated Dockerfile with Copy button
   ├── Direct Docker terminal command
   └── One-Click Container & Image cleanup
```

---

## 🛠️ Tech Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy 2.x, SQLite, Pydantic v2, pydantic-settings, docker-py |
| **Agent / LLM** | Groq SDK (supports `openai/gpt-oss-120b`, `llama-3.3-70b-versatile`, `qwen3.8-27b`) |
| **Frontend** | React 18, Vite, Plain Modern CSS, Custom SVG Icons (Zero external UI libraries) |
| **Testing** | Pytest, unittest.mock (19 tests covering URL validation, stack detection, LLM generation, self-healing retries) |
| **Security** | Aqua Security Trivy |

---

## 📋 Prerequisites

Before running RepoShip, ensure your machine has:
1. **Docker Desktop** installed and actively running.
2. **Python 3.10+** (tested on 3.11 – 3.14).
3. **Node.js 18+** and `npm`.
4. **Git** installed and available in PATH.
5. **Groq API Key**: Free API key from [console.groq.com](https://console.groq.com).
6. *(Optional)* **Trivy** for container vulnerability scans (`winget install AquaSecurity.Trivy` on Windows, or `brew install trivy` on macOS).

---

## ⚡ Quickstart

### 1. Clone the Repository
```bash
git clone https://github.com/Naman-r2/RepoShip.git
cd RepoShip
```

### 2. Backend Setup
```bash
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# macOS / Linux:
source venv/bin/activate

# Install requirements
pip install -r requirements.txt

# Configure environment
cp .env.example .env
```

Open `backend/.env` and supply your Groq key:
```env
GROQ_API_KEY=gsk_your_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-120b
PORT=8000
HOST=0.0.0.0
```

Start the backend:
```bash
uvicorn app.main:app --reload --reload-dir app --port 8000
```
- API Health: `http://localhost:8000/api/health`
- Interactive Swagger API Docs: `http://localhost:8000/docs`

---

### 3. Frontend Setup
In a new terminal:
```bash
cd frontend

# Install dependencies
npm install

# Start Vite dev server
npm run dev
```

Open **`http://localhost:5173`** in your browser.

---

## 🧪 Running Automated Tests

RepoShip includes a full test suite that runs without requiring Docker or an active internet connection (mocked LLM and builder):

```bash
# From the project root
.\backend\venv\Scripts\python.exe -m pytest backend/tests -v
```

All 19 unit & integration tests verify:
- URL regex parsing (valid GitHub vs. invalid URLs)
- Multi-stack detection (Python, Node, Go, Rust, generic fallbacks)
- LLM prompt building, JSON parsing, fence stripping, and missing `FROM` validation
- Groq timeout handling & exponential backoff retries
- Multi-attempt self-healing build retry loops (fails twice, repairs and passes on attempt 3)

---

## 📖 API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Health check endpoint |
| `POST` | `/api/jobs` | Queue a new containerization job (`{"repo_url": "..."}`) |
| `GET` | `/api/jobs` | List recent jobs (newest first) |
| `GET` | `/api/jobs/{id}` | Get full job details, attempts timeline, and logs |
| `DELETE` | `/api/jobs/{id}/container` | Stop running containers & delete Docker image for a job |

---

## 💡 Real-World Self-Healing Example

When containerizing a repository like `Student-record-manager`:
1. **Attempt 1:** The LLM initially chooses `python:3.11-slim` and runs `pip install -r requirements.txt`. Build fails because `psycopg2` requires native PostgreSQL headers (`gcc`, `libpq-dev`).
2. **Attempt 2:** RepoShip captures the compilation failure tail, passes it back to Groq, which diagnoses the missing dependencies and writes an updated Dockerfile adding `gcc` and `libpq-dev`.
3. **Attempt 3:** The LLM refines the image to purge build tools after `pip install`, keeps the image slim, and sets a non-root user. The build succeeds, passes smoke test, and runs a Trivy scan.

---

## 📜 License

MIT License. Built for autonomous developer workflows.
