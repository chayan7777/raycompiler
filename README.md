# Ray Compiler

A multi-language online compiler and project studio with two primary entry points when users arrive:

- **Let's Code** — Interactive Monaco code editor supporting Python, C, C++, Java, JavaScript, TypeScript, Bash (plus Go, Rust, Ruby, and PHP when installed on the runner), custom `stdin`, and instant output/compile error feedback.
- **Check Your Projects** — Persistent SQLite-backed project manager to search, filter by language, inspect past runs, reopen in the editor, or delete projects.

## Architecture

- **Frontend (`frontend/`)**: React + TypeScript + Vite + bundled Monaco Editor. Never displays or references Google Colab to end users.
- **Backend (`backend/`)**: FastAPI API (`/api/languages`, `/api/execute`, `/api/projects`) + SQLite storage (`ray_compiler.db`).
- **Hidden Google Colab Bridge (`colab_runner/Ray_Compiler_Colab_Bridge.ipynb`)**: Optional private execution bridge you can run inside your own Google Colab session. When `COLAB_BRIDGE_URL` is configured in `backend/.env`, the FastAPI backend transparently forwards code execution to Colab in the background. In `hybrid` mode (default), it falls back to local execution if the Colab bridge is not configured or unreachable.

## Quick Start (Single-Command Launch)

```bash
./start.sh
```

Then open `http://127.0.0.1:8000`.

## Quick Start (Development Mode)

### 1. Start the Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

### 2. Start the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Connecting Google Colab as the Hidden Backend

1. Open [Google Colab](https://colab.research.google.com) in your own browser and upload `colab_runner/Ray_Compiler_Colab_Bridge.ipynb`.
2. Run Cell 1 (installs `gcc`, `g++`, `default-jdk`, `nodejs`, `tsx`, `golang-go`, `rustc`, `ruby`, `php`, `cloudflared`, and FastAPI).
3. Run Cell 2 and leave it running. Copy the printed `COLAB_BRIDGE_URL` and `COLAB_BRIDGE_SECRET`.
4. Put those values into `backend/.env`:
   ```env
   EXECUTION_MODE=hybrid
   COLAB_BRIDGE_URL=https://your-tunnel-url.trycloudflare.com
   COLAB_BRIDGE_SECRET=your-printed-secret
   ```
5. Restart the FastAPI backend. End users will continue to see only **Ray Compiler** while code runs on your Colab runtime.
