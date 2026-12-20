import asyncio
import base64
import io
import importlib.util
import json
import logging
import os
import re
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import wave
from functools import lru_cache
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app.memory import WINDOW_MESSAGES, study_memory

from app.mind.graph import LANGGRAPH_AVAILABLE, mind_graph
from app.mind.llm import ACTIVE_MODEL, ACTIVE_PROVIDER, stream_turn
from app.mind.pipeline import study_turn
from app.mind.safety import crisis_turn, is_crisis
from app.mind.state import initial_mind
from app.settings import ALLOWED_ORIGINS
from app.settings import KOKORO_MODEL_PATH, KOKORO_PROVIDER, KOKORO_VOICE, KOKORO_VOICES_PATH, LLM_ENABLED, OPENROUTER_MODEL, WHISPER_DEVICE, WHISPER_MODEL


app = FastAPI(title="Steady API", version="0.3.0")
logger = logging.getLogger("steadybot.api")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)


class ChatResponse(BaseModel):
    reply: str
    mind: dict[str, Any]
    session_id: str
    reply_source: Literal["gemini", "groq", "openrouter", "rules", "safety"]


class HistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=1200)


class StudentPreferences(BaseModel):
    preferred_name: str = Field(default="", max_length=40)
    course: str = Field(default="", max_length=80)
    response_style: Literal["warm", "concise", "direct"] = "warm"
    explanation_style: Literal["hints_first", "examples_first"] = "hints_first"
    focus_minutes: Literal[15, 25, 45] = 25


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str = Field(default="demo", min_length=1, max_length=100)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=8)
    remember_context: bool = False
    voice_enabled: bool = False
    preferences: StudentPreferences = Field(default_factory=StudentPreferences)


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    emotion: Literal["calm", "concern", "hope", "joy"] = "calm"


# Mind state is kept in-process; bounded, opt-in study context and preferences
# are stored separately in SQLite. No inferred psychological scores are saved.
sessions: dict[str, dict[str, Any]] = {}
_tts_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="steady-tts")
_ort_dll_handles = []
_active_tts_provider: str | None = None
_use_cpu_tts_fallback = False


@app.get("/health")
def health():
    # Keep health responsive: importing torch/CUDA can take several seconds.
    configured = _kokoro_assets_available()
    return {
        "status": "ok",
        "pipeline": "langgraph + langchain" if LANGGRAPH_AVAILABLE else "python fallback",
        "llm_enabled": LLM_ENABLED,
        "provider": ACTIVE_PROVIDER,
        "model": ACTIVE_MODEL,
        "storage": "SQLite study memory (opt-in) + in-memory mind state",
        "tts": "kokoro configured" if configured else "not configured",
        "tts_provider": KOKORO_PROVIDER if configured else "unavailable",
        "tts_provider_active": _active_tts_provider or "not initialized",
        "transcription": "faster-whisper" if WHISPER_MODEL else "not configured",
    }


def _kokoro_assets_available() -> bool:
    return bool(
        KOKORO_MODEL_PATH
        and KOKORO_VOICES_PATH
        and os.path.isfile(KOKORO_MODEL_PATH)
        and os.path.isfile(KOKORO_VOICES_PATH)
        and importlib.util.find_spec("kokoro_onnx") is not None
    )


def _warm_kokoro() -> None:
    """Warm Kokoro in the background so app startup and health stay responsive."""
    if _kokoro_assets_available():
        _tts_pool.submit(_kokoro)


app.router.on_startup.append(_warm_kokoro)


@app.post("/chat", response_model=ChatResponse)
def chat(body: ChatRequest):
    crisis = is_crisis(body.message)
    stored = study_memory.load(body.session_id) if body.remember_context and not crisis else {}
    saved_mind = stored.get("mind", {})
    restored_mind = initial_mind()
    if isinstance(saved_mind.get("goal"), dict):
        restored_mind["goal"].update(saved_mind["goal"])
    if saved_mind.get("student", {}).get("topic"):
        restored_mind["student"]["topic"] = saved_mind["student"]["topic"]
    mind = sessions.setdefault(body.session_id, restored_mind)
    history = stored.get("history") if stored.get("history") else [turn.model_dump() for turn in body.history][-WINDOW_MESSAGES:]
    preferences = body.preferences.model_dump() if "preferences" in body.model_fields_set else stored.get("preferences", StudentPreferences().model_dump())
    memory_summary = stored.get("summary", "")
    if mind_graph:
        result = mind_graph.invoke({
            "message": body.message,
            "history": history,
            "memory_summary": memory_summary,
            "preferences": preferences,
            "mind": mind,
            "fallback_reply": "",
            "reply": "",
            "reply_source": "rules",
            "safety": False,
        })
        reply, updated, source = result["reply"], result["mind"], result["reply_source"]
    elif is_crisis(body.message):
        reply, updated = crisis_turn(mind)
        source = "safety"
    else:
        reply, updated = study_turn(
            body.message, mind, history=history
        )
        source = "rules"

    if source not in {"gemini", "groq", "openrouter", "safety"}:
        raise HTTPException(
            status_code=503,
            detail="The reasoning model did not return a valid reply. Check provider access, model availability, and account billing.",
        )

    sessions[body.session_id] = updated
    if body.remember_context and not crisis:
        study_memory.save_turn(
            body.session_id, body.message, reply, updated, preferences,
            prior_history=[turn.model_dump() for turn in body.history if not is_crisis(turn.content)],
        )
    return ChatResponse(reply=reply, mind=updated, session_id=body.session_id, reply_source=source)


@app.get("/memory/{session_id}")
def get_memory(session_id: str):
    memory = study_memory.load(session_id)
    return {
        "summary": memory["summary"],
        "preferences": memory["preferences"],
        "recent_messages": len(memory["history"]),
        "window_messages": WINDOW_MESSAGES,
    }


@app.put("/memory/{session_id}")
def put_memory_preferences(session_id: str, preferences: StudentPreferences):
    study_memory.update_preferences(session_id, preferences.model_dump())
    return {"ok": True, "preferences": preferences.model_dump()}


@app.delete("/memory/{session_id}")
def delete_memory(session_id: str):
    study_memory.clear(session_id)
    sessions.pop(session_id, None)
    return {"ok": True, "session_id": session_id}


def _run_turn(body: ChatRequest) -> ChatResponse:
    """Run the same guarded graph used by /chat; shared with stream and check-in."""
    return chat(body)


def _sentence_chunks(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]


@lru_cache(maxsize=1)
def _kokoro():
    if not _kokoro_ready():
        return None
    os.environ.setdefault("ONNX_PROVIDER", KOKORO_PROVIDER)
    from kokoro_onnx import Kokoro
    engine = Kokoro(KOKORO_MODEL_PATH, KOKORO_VOICES_PATH)
    global _active_tts_provider
    session_providers = engine.sess.get_providers()
    _active_tts_provider = (
        "CUDAExecutionProvider" if "CUDAExecutionProvider" in session_providers
        else session_providers[0] if session_providers else "unavailable"
    )
    logger.info("Kokoro session initialized with %s", _active_tts_provider)
    return engine


@lru_cache(maxsize=1)
def _kokoro_cpu():
    """Build a cached CPU session for the rare case CUDA returns empty audio."""
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    session = ort.InferenceSession(KOKORO_MODEL_PATH, providers=["CPUExecutionProvider"])
    return Kokoro.from_session(session, KOKORO_VOICES_PATH)


def _prepare_onnx_dlls() -> None:
    """Preload PyTorch's matching CUDA/cuDNN DLLs for ONNX Runtime on Windows."""
    if os.name != "nt" or KOKORO_PROVIDER != "CUDAExecutionProvider" or _ort_dll_handles:
        return
    try:
        torch_spec = importlib.util.find_spec("torch")
        if torch_spec and torch_spec.origin:
            # Importing torch preloads CUDA/cuDNN dependencies that ORT's CUDA
            # provider DLL imports. Registering the directory alone is not enough
            # for all Windows loader paths (it can otherwise silently fall back to CPU).
            import torch
            torch_lib = Path(torch.__file__).resolve().parent / "lib"
            if torch_lib.is_dir():
                _ort_dll_handles.append(os.add_dll_directory(str(torch_lib)))
                torch_cuda = getattr(torch.version, "cuda", None)
                if torch_cuda and not torch_cuda.startswith("12."):
                    logger.warning(
                        "PyTorch bundles CUDA %s; ONNX Runtime 1.20 expects CUDA 12.x and cuDNN 9.x",
                        torch_cuda,
                    )
                else:
                    logger.info("Preloaded ONNX CUDA dependencies from PyTorch %s", torch_cuda or "CPU build")
    except (ImportError, OSError, ValueError):
        logger.debug("PyTorch CUDA DLL directory was not available", exc_info=True)


@lru_cache(maxsize=1)
def _kokoro_ready() -> bool:
    """Return true only when Kokoro assets and the requested ONNX provider exist."""
    if not _kokoro_assets_available():
        return False
    try:
        _prepare_onnx_dlls()
        import onnxruntime as ort
        return KOKORO_PROVIDER in ort.get_available_providers()
    except (ImportError, OSError):
        return False


def _wav_b64(sentence: str, emotion: str) -> str | None:
    global _active_tts_provider, _use_cpu_tts_fallback
    try:
        speed = {"concern": .88, "calm": .95, "hope": 1.02, "joy": 1.08}.get(emotion, .95)
        if _use_cpu_tts_fallback:
            engine = _kokoro_cpu()
            samples, sample_rate = engine.create(sentence, voice=KOKORO_VOICE, speed=speed, lang="en-us")
        else:
            engine = _kokoro()
            if engine is None:
                return None
            try:
                samples, sample_rate = engine.create(sentence, voice=KOKORO_VOICE, speed=speed, lang="en-us")
            except ValueError as error:
                if KOKORO_PROVIDER != "CUDAExecutionProvider" or "zero-size array" not in str(error):
                    raise
                logger.warning("CUDA Kokoro returned empty audio; retrying this and future speech on CPU")
                cpu_engine = _kokoro_cpu()
                samples, sample_rate = cpu_engine.create(sentence, voice=KOKORO_VOICE, speed=speed, lang="en-us")
                _use_cpu_tts_fallback = True
                _active_tts_provider = "CPUExecutionProvider (CUDA empty-output fallback)"
        import numpy as np
        audio = np.asarray(samples, dtype=np.float32)
        pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(sample_rate)
            wav.writeframes(pcm.tobytes())
        return base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception as error:
        # Keep the full traceback: a None result otherwise makes model, voice,
        # provider, and inference errors indistinguishable in the UI.
        logger.exception("Kokoro synthesis failed (%s)", type(error).__name__)
        return None


@app.post("/chat/stream")
async def chat_stream(body: ChatRequest):
    crisis = is_crisis(body.message)
    stored = study_memory.load(body.session_id) if body.remember_context and not crisis else {}
    restored_mind = initial_mind()
    saved_mind = stored.get("mind", {})
    if isinstance(saved_mind.get("goal"), dict):
        restored_mind["goal"].update(saved_mind["goal"])
    if saved_mind.get("student", {}).get("topic"):
        restored_mind["student"]["topic"] = saved_mind["student"]["topic"]
    mind = sessions.setdefault(body.session_id, restored_mind)
    history = stored.get("history") or [turn.model_dump() for turn in body.history][-WINDOW_MESSAGES:]
    preferences = body.preferences.model_dump() if "preferences" in body.model_fields_set else stored.get("preferences", StudentPreferences().model_dump())
    memory_summary = stored.get("summary", "")

    if crisis:
        reply, updated = crisis_turn(mind)
        source = "safety"
        sessions[body.session_id] = updated
        if body.remember_context:
            # Do not store crisis content or include it in the student's memory.
            pass
        async def safety_events():
            yield f"event: meta\ndata: {json.dumps({'mind': updated, 'session_id': body.session_id, 'reply_source': source, 'audio_available': False}, ensure_ascii=False)}\n\n"
            yield f"event: text\ndata: {json.dumps({'index': 0, 'text': reply}, ensure_ascii=False)}\n\n"
            yield "event: done\ndata: {}\n\n"
        return StreamingResponse(safety_events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    fallback_reply, fallback_mind = study_turn(body.message, mind, history=history)
    loop = asyncio.get_running_loop()
    events_queue: asyncio.Queue[tuple[str, dict[str, Any] | None]] = asyncio.Queue()
    submitted_audio = []
    audio_lock = threading.Lock()
    mind_for_turn = {"value": fallback_mind}

    def push(event: str, payload: dict[str, Any] | None = None) -> None:
        loop.call_soon_threadsafe(events_queue.put_nowait, (event, payload))

    def update_mind(updated: dict[str, Any]) -> None:
        mind_for_turn["value"] = updated
        push("mind", {"mind": updated})

    def stream_worker() -> None:
        index = 0
        def speak_sentence(sentence: str) -> None:
            nonlocal index
            current_index = index
            index += 1
            # Without requested voice, never hold the readable reply on TTS.
            if not body.voice_enabled or not _kokoro_assets_available():
                push("text", {"index": current_index, "text": sentence})
                return
            emotion = mind_for_turn["value"].get("emotion", {}).get("name", "calm")
            future = _tts_pool.submit(_wav_b64, sentence, emotion)
            callback_finished = threading.Event()
            def audio_ready(task):
                try:
                    audio = task.result()
                    # Emit transcript and audio back-to-back only after this sentence's
                    # audio is ready. The client reveals the transcript at playback start.
                    if audio:
                        push("audio", {"index": current_index, "mime": "audio/wav", "text": sentence, "audio": audio})
                    else:
                        push("text", {"index": current_index, "text": sentence})
                        push("audio_unavailable", {"index": current_index})
                except Exception as error:
                    logger.info("Sentence audio unavailable (%s)", type(error).__name__)
                    push("text", {"index": current_index, "text": sentence})
                    push("audio_unavailable", {"index": current_index})
                finally:
                    callback_finished.set()
            future.add_done_callback(audio_ready)
            with audio_lock:
                submitted_audio.append((future, callback_finished))

        try:
            reply, updated, source = stream_turn(
                body.message, mind, history, fallback_reply, fallback_mind,
                memory_summary, preferences, speak_sentence, update_mind,
            )
        except Exception as error:
            logger.warning("Streaming response failed (%s); no reply was sent", type(error).__name__)
            reply, updated, source = "", fallback_mind, "unavailable"
        if source == "unavailable":
            if index:
                push("reset", {})
            push("error", {
                "code": "reasoning_unavailable",
                "message": "I couldn’t get a reply from the reasoning model. Check the provider, model access, or account billing, then try again.",
            })
        sessions[body.session_id] = updated
        if body.remember_context and source != "unavailable":
            study_memory.save_turn(
                body.session_id, body.message, reply, updated, preferences,
                prior_history=[turn.model_dump() for turn in body.history if not is_crisis(turn.content)],
            )
        push("meta", {"mind": updated, "session_id": body.session_id, "reply_source": source})
        with audio_lock:
            pending = list(submitted_audio)
        for task, callback_finished in pending:
            task.result()
            callback_finished.wait()
        push("done", {})

    async def events():
        # This is a fast configuration signal, not a blocking CUDA probe. The
        # client never substitutes device speech; failed neural audio is reported
        # as text with an audio_unavailable event.
        push("meta", {"mind": fallback_mind, "session_id": body.session_id, "reply_source": ACTIVE_PROVIDER or "unavailable", "audio_available": body.voice_enabled and _kokoro_assets_available()})
        worker = asyncio.create_task(asyncio.to_thread(stream_worker))
        while True:
            event, payload = await events_queue.get()
            yield f"event: {event}\ndata: {json.dumps(payload or {}, ensure_ascii=False)}\n\n"
            if event == "done":
                break
        await worker

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/tts")
async def synthesize_speech(body: TTSRequest):
    """Synthesize a complete reply when sentence audio was absent from SSE."""
    if not _kokoro_assets_available():
        raise HTTPException(status_code=503, detail="Kokoro model or voice assets are missing. Check KOKORO_MODEL_PATH and KOKORO_VOICES_PATH.")
    try:
        audio = await asyncio.get_running_loop().run_in_executor(
            _tts_pool, _wav_b64, body.text, body.emotion
        )
    except Exception as error:
        logger.exception("Kokoro fallback synthesis failed")
        raise HTTPException(status_code=503, detail="Kokoro failed to synthesize this reply.") from error
    if not audio:
        raise HTTPException(status_code=503, detail="Kokoro returned no audio. Check the configured ONNX execution provider and backend logs.")
    return {"audio": audio, "mime": "audio/wav"}


@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    if not WHISPER_MODEL:
        raise HTTPException(status_code=503, detail="Local transcription is not configured. Set WHISPER_MODEL to enable Faster-Whisper.")
    if file.content_type and not file.content_type.startswith("audio/"):
        raise HTTPException(status_code=415, detail="Please send an audio recording.")
    contents = await file.read(15 * 1024 * 1024 + 1)
    if len(contents) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Recording is too large; try a shorter voice message.")
    try:
        model = _whisper_model()
        text = await asyncio.to_thread(_transcribe_bytes, model, contents)
        return {"text": text}
    except HTTPException:
        raise
    except Exception as error:
        logger.warning("Transcription unavailable (%s)", type(error).__name__)
        raise HTTPException(status_code=503, detail="Local transcription could not process this recording. Check the optional voice dependencies and model settings.") from error


@lru_cache(maxsize=1)
def _whisper_model():
    from faster_whisper import WhisperModel
    return WhisperModel(WHISPER_MODEL, device=WHISPER_DEVICE, compute_type="int8" if WHISPER_DEVICE == "cpu" else "float16")


def _transcribe_bytes(model, contents: bytes) -> str:
    from faster_whisper.audio import decode_audio
    samples = decode_audio(io.BytesIO(contents), sampling_rate=16000)
    segments, _info = model.transcribe(samples, language="en", vad_filter=True)
    return " ".join(segment.text.strip() for segment in segments).strip()


@app.post("/checkin", response_model=ChatResponse)
async def checkin(session_id: str = "demo", goal: str = "your focus step", remember_context: bool = False):
    body = ChatRequest(message=f"The student's focus block has ended. Their goal was: {goal[:120]}. Gently invite a brief reflection on how it went, then offer them a choice about what comes next. Do not assume success or failure.", session_id=session_id, remember_context=remember_context)
    return await asyncio.to_thread(_run_turn, body)


@app.post("/reset")
def reset(session_id: str = "demo"):
    sessions.pop(session_id, None)
    study_memory.clear(session_id)
    return {"ok": True, "session_id": session_id}
