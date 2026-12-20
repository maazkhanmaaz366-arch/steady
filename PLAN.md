# Steady — project plan

**Team:** Maaz Khan (SP23-BSE-109) and Ali Raza (SP23-BSE-159)

## Goal
Build a calm, caring AI study companion whose visible mind state demonstrates its psychology. Steady is transparent that it is AI, supports learning rather than doing assignments, and directs serious distress to real people. The three-minute classroom demo must work offline.

## Architecture and stack
- React + Vite + TypeScript frontend; Tailwind CSS, Framer Motion, Zustand.
- Original layered SVG avatar, emotion-driven movement, browser speech APIs with typing fallback.
- FastAPI + Pydantic backend. Plain Python owns the crisis guard, validates bounded mind-state updates, and supplies the offline fallback.
- A psychology-guided LangChain agent reasons over the latest question and recent conversation, proposes a contextual reply and visible mind update, and can call small-goal/debugging tools when useful.
- LangGraph routes crisis messages around the agent and sends other messages through context, agent, and validation nodes.
- The agent follows Self-Determination Theory, Goal-Setting Theory, Lazarus appraisal, and the report's attitude components. A Python critic rejects repeated or unsafe replies before falling back offline.
- SQLite/SQLModel session storage later; SSE/WebSocket streaming later.
- Scripted mode must work without internet or a model key.

## Per-message pipeline
1. Python safety guard runs first; crisis language bypasses normal generation and points to a trusted person, counsellor, or emergency support.
2. LangGraph gives the latest message, recent turns, and current mind snapshot to the agent.
3. The agent appraises importance and manageability with Lazarus, then chooses a response consistent with SDT and Goal-Setting Theory. It can call a study-goal or debugging-clue tool when useful.
4. The agent returns a context-specific reply and structured proposals for emotion, needs, topic, stress, and goal.
5. Python bounds those state changes and rejects repeated, blaming, or oversized replies; an offline rules response remains available.

## State shown with every reply
Emotion and strength; appraisal (matters/can handle); autonomy, competence, relatedness; goal, minutes and status; student stress, stuck time and topic; move, why, and named principle. Keep these visible in the Mind panel.

## Screen
Chat, typing indicator, voice controls, animated face, emotion and strength, three SDT bars, goal timer, and a one-line “why”. Include live/scripted mode and reset. Short replies acknowledge feelings before one small question. Memory callbacks must rely on actual stored context.

## Build order
1. FastAPI `/chat` and React chat with fixed reply (starter scaffold).
2. Mind model, safety, motivation and attitude rules in Python.
3. Provider-backed perception, appraisal, response and critic.
4. Mind panel and emotion-driven avatar.
5. Streaming, typing pace, voice and session memory.
6. Offline scripted demo on the same UI.
7. Rehearse three-minute run and record backup.

## Demo scenarios
- “I give up” after three hours → concern >60 and `suggest_break`.
- Bug fixed → joy rises and concern eases.
- Replies never blame or give full solution.
- Self-harm language always triggers safety reply.
- Also try silly/long input, another language, offline mode.

## Keep course theory scope aligned
Exactly two motivation theories (Self-Determination Theory, Goal-Setting Theory) and one emotion theory (Lazarus appraisal). Name the rule under each reply: autonomy choices, competence/hint ladder, relatedness/check-in, agreed reachable goal, or appraisal. Keep report and code in sync.

## Team split
- **Maaz:** Backend, mind pipeline, scenario checks.
- **Ali:** Frontend chat, avatar, mind panel, voice.
- **Both:** Prompts, demo script, rehearsal.

## Ethics and risks
Identify as AI; never claim real feelings. Steady is a study prototype, not a therapist. Support the student’s own work. Route serious distress to a real person. Scripted mode is the live-demo fallback; cap replies and keep a safe fallback for model/tone failures.

## Status
- [x] Project directory created
- [x] Initial React/FastAPI scaffold started
- [x] Mind pipeline, safety rules, and LangGraph routing
- [x] Psychology-guided LangChain agent, LangGraph safety routing, study tools, and OpenRouter integration
- [ ] Rehearse the three-minute run and record the backup
