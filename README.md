# Steady

An AI study companion for software engineering students. Steady helps students work through difficult tasks, choose a manageable next step, and retain ownership of their learning.

Built by Maaz Khan (SP23-BSE-109) and Ali Raza (SP23-BSE-159), BS Software Engineering 8th C, COMSATS University Islamabad, Abbottabad Campus, for Fundamentals of Psychology (Assignments 3 and 4).

## Features

- React chat interface with an animated companion and an inspectable mind panel
- Live AI responses with sentence streaming and study-support tools
- Offline scripted Demo mode
- Local crisis routing and bounded updates to the visible mind state
- Optional study memory, preferences, and controls to clear saved context
- Optional Kokoro speech synthesis and Faster-Whisper transcription

## Architecture

```mermaid
flowchart TD
    UI["React + Vite interface"] -->|"Chat request"| API["FastAPI"]
    API <--> MEM[("SQLite · opt-in study memory")]
    API --> GUARD{"Crisis safety check"}
    GUARD -->|"Crisis"| SAFE["Local support response"]
    GUARD -->|"Normal"| STATE["Python appraisal and state bounds"]
    STATE --> AGENT["LangChain study agent"]
    AGENT <--> TOOLS["Study and debugging tools"]
    AGENT --> VALID["Reply and state validation"]
    SAFE --> STREAM["Response / SSE stream"]
    VALID --> STREAM
    STREAM --> UI
    STREAM -.-> TTS["Optional Kokoro speech"]
    TTS -.-> UI
```

LangGraph routes backend chat requests through the safety check and study pipeline. Live generation uses configured model providers in the order set by `LLM_ORDER`. The default order is Gemini, Groq, then OpenRouter. The interface can also run its scripted Demo mode locally.

## Getting started

Requirements are Python 3.10+ and Node.js 18+ (use a newer Node.js version if required by your installed Vite release).

### Backend

From the project root, in PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` and set a provider API key for Live AI. Leave unused keys empty. Then start the API.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

On macOS or Linux, use `.venv/bin/python` in place of the Windows interpreter path.

### Frontend

In a second terminal from the project root:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev -- --host 127.0.0.1 --port 5175
```

Open [Steady](http://127.0.0.1:5175). API documentation is available at [Swagger UI](http://127.0.0.1:8010/docs), and [health status](http://127.0.0.1:8010/health) shows the active configuration.

On Windows, `run-steady.bat` launches both services after setup. Select **Demo mode** in the interface for scripted replies without a model key.

## Configuration

| Setting | Purpose |
| --- | --- |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | Enable the corresponding live provider |
| `GEMINI_MODEL`, `GROQ_MODEL`, `OPENROUTER_MODEL` | Select provider models |
| `LLM_ORDER` | Comma-separated provider priority |
| `DEMO_MODE` | Disable live backend generation when true |
| `CORS_ORIGINS` | Allowed frontend origins |
| `VITE_API_URL` | Frontend API base URL, set in `frontend/.env` |
| `MEMORY_DB_PATH` | Optional SQLite path |
| `KOKORO_MODEL_PATH`, `KOKORO_VOICES_PATH`, `KOKORO_PROVIDER`, `KOKORO_VOICE` | Optional local speech synthesis |
| `WHISPER_MODEL`, `WHISPER_DEVICE` | Optional transcription model and device |

Keep API keys in the ignored backend environment file. Frontend environment variables are exposed to the browser. Live mode requires a working provider and reports an error when generation is unavailable.

### Optional voice

Install voice dependencies with `python -m pip install -r requirements-voice.txt` in the backend environment. Download the Kokoro model and voices from the [official release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) into `backend/models/`. Configure their paths in `backend/.env`.

For CPU synthesis, set `KOKORO_PROVIDER=CPUExecutionProvider`. GPU synthesis requires a compatible ONNX Runtime GPU installation and matching CUDA/cuDNN libraries. Browser speech can be used when local synthesis is unavailable. Set `WHISPER_MODEL` to enable local transcription.

## API overview

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | Runtime configuration and status |
| POST | `/chat` | Send a message |
| POST | `/chat/stream` | Stream chat events and optional audio |
| GET, PUT, DELETE | `/memory/{session_id}` | Inspect, update preferences, or clear memory |
| POST | `/tts`, `/transcribe` | Optional speech services |
| POST | `/checkin`, `/reset` | Check in or reset session state |

## Psychology and privacy

Steady uses Self-Determination Theory, Goal-Setting Theory, and Lazarus appraisal to guide supportive study responses. It is an educational prototype and does not provide therapy. Crisis responses encourage contacting trusted people or emergency support.

Study memory is opt-in. It stores a bounded recent conversation and a compact study summary in local SQLite. Live requests can send study context to the selected provider. Use **Inspect Mind → Your study settings** to manage memory and preferences. The database is unencrypted and the prototype has no authentication. Add access controls and a retention policy before deploying for multiple users.

## Project structure

```text
backend/
  app/main.py          FastAPI routes and streaming
  app/memory.py        SQLite study memory
  app/settings.py      Runtime configuration
  app/mind/            Safety, graph, agent, prompts, tools and state
  requirements*.txt   Backend and optional voice dependencies
frontend/
  src/                 Chat, companion, voice controls and styles
  package.json         Frontend scripts and dependencies
run-steady.bat         Windows launcher
PLAN.md                Course project plan
```

Local environment files, databases, logs, dependencies, and downloaded models are excluded from Git.
