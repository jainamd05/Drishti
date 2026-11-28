# Drishti

**You don't need to learn technology. Technology learns you.**

Drishti is a voice-first, multilingual (English, हिन्दी, मराठी, ગુજરાતી) personal environment for elderly people, people new to smartphones and regional-language speakers. You talk to it through a floating microphone while the app stays on screen. It understands what you mean, acts through a validated set of tools, asks before anything consequential, and rebuilds its own home screen when you ask.

This is a working MVP: a FastAPI + SQLite backend with an AI agent, tool registry, scheduler and versioned adaptive UI, plus a mobile-first progressive web app (PWA).

---

## Quick start (Windows / macOS / Linux)

Requires Python 3.10+.

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn drishti.main:create_app --factory --host 0.0.0.0 --port 8000
```

Open http://localhost:8000. On first launch you go through onboarding: language, name, screen comfort, important people and daily help. Every step is skippable.

Tap the microphone and say **“Add a task buy milk”**, then **“Open tasks”**. Built-in commands cover tasks, notes, relative reminders and screen navigation. Say “help” to hear examples. For free-form requests, multi-step conversations and the full Hindi demo, set `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` in the project-root `.env` and restart uvicorn. If you need a new `.env`, start with `.env.example`. Keep any existing keys when updating it.

To try it on a phone, see [PHONE_TRYOUT.md](PHONE_TRYOUT.md).

## Environment variables

See [.env.example](.env.example). Keys are read only by the server.

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude for understanding and tool calling. Default model `claude-opus-5-5` at `low` effort, for quick spoken replies. |
| `GEMINI_API_KEY` | Alternative provider (Google Gemini, `gemini-2.5-flash`). |
| `DRISHTI_LLM_PROVIDER` | Auto-detects Claude or Gemini from configured keys and uses `local` commands without keys. Set `local` to force built-in commands or `none` to disable voice understanding. |
| `DRISHTI_ANTHROPIC_MODEL`, `DRISHTI_ANTHROPIC_EFFORT`, `DRISHTI_GEMINI_MODEL` | Model tuning. |
| `DRISHTI_ANTHROPIC_FALLBACKS` | Server-side refusal fallbacks are on (`default`). Set `off` to disable. |
| `DRISHTI_DB` | SQLite path (default `data/drishti.db`). |
| `DRISHTI_TIMEZONE` | Default `Asia/Kolkata`. |
| `DRISHTI_SCHEDULER_SECONDS` | How often reminders and automations are checked (default 15). |
| `DRISHTI_WEATHER` | `0` disables the Open-Meteo weather lookup. |

## Docker

```sh
cp .env.example .env    # add your key
docker compose up --build
```

The app is served on port 8000, and data lives in the `drishti-data` volume. (The Dockerfile follows the standard Python/uvicorn pattern. Docker was not running on the machine where this MVP was built, so the image build itself was not exercised there.)

## Tests

```sh
cd backend
python -m pytest -q
```

The suite covers:

- **Unit tests:** date parsing, recurrence, quiet hours, tool validation, permissions, idempotency, undo, UI-schema validation and versioning, memory retrieval and consent, scheduler and automation conditions (cooldowns, caps, global rate limit, quiet hours).
- **Integration tests:** multi-intent requests, context references ("this contact"), confirmation followed by a spoken correction and then "yes", corrections that update instead of duplicating, retried and repeated utterances not duplicating, partial-failure reporting, language switch, WebSocket turns, onboarding, touch actions, notification actions, and persistence across a restart.

Cloud integration tests use a scripted model or mock transport. Built-in voice tests exercise the real command interpreter through the WebSocket and HTTP endpoints.

---

## Architecture

```
web/ (PWA, no build step)                    backend/drishti/ (FastAPI)
 ├─ js/app.js        router, screens, touch   ├─ main.py          REST + /ws WebSocket + static files
 ├─ js/voice.js      floating voice controller├─ agent/
 ├─ js/components.js adaptive home renderer   │   ├─ orchestrator.py  context → LLM → tools → reply
 ├─ js/screens.js    full screens             │   ├─ providers.py     Claude / Gemini / scripted (tests)
 ├─ js/onboarding.js voice-first onboarding   │   └─ prompts.py
 ├─ js/i18n.js       en / hi / mr / gu labels ├─ tools/builtin.py  ~50 typed tools (the registry)
 ├─ js/api.js        REST, WebSocket, offline ├─ executor.py       validation → permission → confirmation
 └─ sw.js            offline app shell        │                    → idempotency → execute → record/undo
                                              ├─ scheduler.py      reminders + automation engine
                                              ├─ ui_schema.py      validated interface schema
                                              ├─ uiconfig.py       versioned interface history
                                              ├─ memory.py         relevant-memory retrieval
                                              ├─ timeutil.py       dates, recurrence, quiet hours
                                              └─ db.py             SQLite + migrations
```

**Voice pipeline.** The browser recognises speech and sends the text plus a *structured screen context* over the WebSocket: the current screen, selected item IDs, numbered visible items and any open dialog. The orchestrator then:

1. Adds the current local time, pending confirmations, a contacts overview, only the *relevant* memories, the interface state and the last few turns.
2. Lets the model pick tools.
3. Runs read-only lookups in parallel and changes in order, all through the executor.
4. Streams states back (`processing → executing → awaiting_confirmation → reply`). The browser speaks the reply in the reply's language.

**Executor** (`executor.py`). Every action passes through it, whether it comes from voice, touch or the scheduler:

- Typed validation (Pydantic), then permission checks (Settings → Permissions).
- Confirmation gating for consequential tools: calls, messages, deletes, permission changes, bulk reschedules and merges. A precheck runs first, so the user is never asked to approve something that cannot work.
- Idempotent operation IDs. A retried or repeated voice turn cannot act twice.
- Execution inside a transaction, then a record in `tool_executions` (which is the action history) with an undo snapshot.
- Change events pushed to every open screen.

Success is reported only after the handler returns.

**Adding a capability** means writing one Pydantic input model and a handler, then decorating it with `@reg(...)` in `tools/builtin.py`. The model discovers it automatically from the registry.

**Adaptive UI.** The home screen is a JSON layout validated against `ui_schema.py`:

- The component registry covers greeting, today's schedule, reminders, tasks, contact tiles, quick actions, notifications, stats, notes, shopping list, an expenses chart, the week calendar, memory and weather.
- The layout also controls appearance (theme, contrast, text and button scale, accent), navigation (full or simple, which screens) and per-component filters, sort, size and emphasis.
- The AI can only produce such configs, never code. Home and Settings can never be removed.
- Every change is a new version. Undo, reset and restore work by voice or from Settings → Home layout.

**Scheduler.** Every 15 s it fires due reminders (recurring ones advance automatically) and evaluates automation rules: `schedule`, `task_overdue`, `reminder_unacknowledged`, `event_upcoming` and `task_completed`, each with conditions and exceptions. Loops and storms are prevented by:

- unique dedupe keys per occurrence
- per-target fire caps and cooldowns
- a global cap of 6 automation notifications per hour
- quiet hours, which hold non-urgent notifications

### Database

SQLite with versioned migrations (`schema_migrations`), indexed, using portable SQL (TEXT/INTEGER/REAL, ISO timestamps, JSON as TEXT) so it can move to PostgreSQL. Tables:

`users`, `contacts`, `tasks` (parent and dependencies), `reminders`, `events`, `notes`, `lists`, `list_items`, `expenses`, `memories`, `automation_rules`, `rule_fires`, `notifications`, `ui_configs` (version history), `conversations`, `conversation_turns`, `tool_executions` (action history and undo), `connected_services`.

---

## Implemented features

- **Floating voice controller** that persists across navigation and never covers the screen. It has all nine states (idle, connecting, listening, processing, executing, speaking, awaiting confirmation, error, disconnected), a live waveform from the real microphone signal, mute and stop controls, an expandable transcript, and a text box as the alternative to speech.
  - Natural pauses: it waits for the sentence to continue.
  - Barge-in: speaking over Drishti stops its speech.
  - Echo filtering, so it ignores its own voice.
  - Automatic restart after browser silence timeouts.
  - After repeated recognition failures it moves the user to typing and the on-screen buttons.
- **Multilingual.** All interface labels exist in four languages. Replies follow the user's language, including mixed Hinglish. The interface language can be changed by voice. Relationship words in all four languages ("son", "बेटा", "मुलगा", "દીકરો") resolve contacts.
- **Context awareness.** "This contact", "the second one" and "these tasks" resolve against what is actually on screen. Tap rows to select them.
- **Contacts.** Regional-script names, nicknames, relationships (remembered automatically), pinning, duplicate detection and merging, and call/SMS/WhatsApp through the phone's own apps after confirmation.
- **Reminders** (clearly labelled as app notifications, not alarms): recurring schedules (hourly, daily with several times, weekly by day, monthly, yearly, until a date), snooze, completion tracking, follow-ups, and an option to set a *real* alarm in the Android Clock app.
- **Tasks:** priorities, deadlines, sub-steps from goal breakdown, dependencies (blocked until done), recurring tasks, rescheduling overdue tasks (with confirmation), and a daily or weekly schedule with conflict detection.
- **Calendar, notes, shopping lists, expenses** (monthly totals, category chart, budget), search across everything, exact calculation, weather (Open-Meteo), and opening Maps, YouTube or Android settings pages.
- **Personal memory:** consented, viewable, correctable and deletable. Only relevant memories are sent to the AI. Conversation text is kept for 24 hours as short-term context only, and audio is never stored.
- **Proactive engine:** rules from natural language ("if I haven't done it 30 minutes after it's due, remind me again"), morning briefings, quiet hours, a proactive on/off switch, and pause, edit or delete for any rule.
- **Onboarding:** language by touch or by saying it, name, comfort options (bigger text, simpler screens, contrast), important people and daily help. It generates the first personalised dashboard.
- **Trust:** confirmation cards for consequential actions, a per-action history with undo, permissions, data export, and delete-all.
- **Offline:** the last state snapshot stays readable offline. Touch changes made offline are queued and replayed safely, using idempotent operation IDs, when the connection returns. The app clearly says that voice needs a connection.
- **Accessibility:** scalable text and touch targets (44 px × button scale), high contrast, dark mode, reduced motion, a skip link, labelled controls and a bottom navigation bar on phones.

## Known limitations (stated plainly)

- **Web app, not a native Expo build.** The plan recommends React Native/Expo. This MVP is a PWA because no Android SDK was available to build and verify a native app. The backend, tool registry and UI schema are client-agnostic, so an Expo client can reuse them unchanged.
- **Speech runs in the browser** (Web Speech API). It works best in Chrome on Android and desktop. Recognition quality, Marathi and Gujarati voices, and noise handling depend on the device. Phones need **HTTPS** for the microphone (see PHONE_TRYOUT.md).
  - Mixed-language speech is recognised in the selected language's recogniser. Hindi handles Hinglish well.
  - There is no server-side streaming speech-to-speech provider yet. The provider adapter pattern is where it would go.
- **Notifications** are shown while Drishti is open or in a background tab: system notifications through the service worker, a spoken summary when enabled, and in-app. Notifications while the browser is **fully closed** would need Web Push (VAPID) or a native build. That is not implemented.
- **Calls and messages** open the dialer, SMS app or WhatsApp pre-filled. The user presses call or send, because browsers can't place calls. Opening those apps needs a tap, so after a spoken "yes" Drishti shows a big button.
- **Android settings and Clock alarms** open through `intent:` links, which work in Chrome on Android only.
- **Native contacts import, calendar sync, and document/image explanation** are not connected.
- **Action summaries** in history are in English. Confirmation cards for calls, messages and deletions, and all labels, are localised.
- **Single user per server**, with no login. Run it on your own computer or a private server.
- Browser transcription, playback volume and microphone permissions depend on the phone. Use the first voice check in the phone guide to verify them on the device.

## Previous prototype

The original static prototype is preserved in `_legacy/` for reference. It can be deleted.
