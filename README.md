# Drishti

**You don't need to learn technology. Technology learns you.**

Drishti is a voice-first, multilingual (English, हिन्दी, मराठी, ગુજરાતી) assistant for elderly people, people new to smartphones and regional-language speakers. You talk to it through a floating button. It understands what you mean, acts through a validated set of tools and asks before anything consequential.

It has three parts:

| Part | Folder | What it is |
|---|---|---|
| Backend | `backend/` | FastAPI + SQLite server with the AI agent, tools and scheduler. **Always required.** |
| Android app | `mobile/` | Flutter app with the floating orb, voice conversation and phone alarms. |
| Web app | `web/` | Browser version (PWA), served by the backend. |

The phone or browser is only the front end. AI calls and data stay on the machine that runs the backend.

## Contents

1. [Requirements](#1-requirements)
2. [Get the code](#2-get-the-code)
3. [Configure `.env`](#3-configure-env)
4. [Run the backend](#4-run-the-backend)
5. [Connect your phone](#5-connect-your-phone)
6. [Build and install the Android app](#6-build-and-install-the-android-app)
7. [First-time setup on the phone](#7-first-time-setup-on-the-phone)
8. [Using Drishti](#8-using-drishti)
9. [Troubleshooting](#9-troubleshooting)
10. [Reference](#10-reference)

---

## 1. Requirements

| For | You need |
|---|---|
| Backend | Python 3.10 or newer, Git, internet access |
| AI understanding | A [Google Gemini](https://aistudio.google.com/apikey) or [Anthropic](https://console.anthropic.com) API key |
| Phone access | [cloudflared](https://github.com/cloudflare/cloudflared) (free, no account needed for quick tunnels) |
| Building the app | Flutter 3.50.1 (Dart 3.14) or newer, Android Studio or the Android command-line tools |
| Phone | Android, with the Google app (or another speech recognition service) enabled |

If someone gives you a built APK, you can skip the Flutter and Android requirements.

## 2. Get the code

The Android app is on the `flutter-app` branch.

```sh
git clone -b flutter-app https://github.com/jainamd05/Drishti.git
cd Drishti
```

## 3. Configure `.env`

Create `.env` in the project root (next to this README). It is ignored by Git.

```sh
cp .env.example .env        # Linux / macOS
```

```powershell
copy .env.example .env      # Windows
```

For Gemini, set these lines:

```ini
GEMINI_API_KEY=your_key_here
DRISHTI_GEMINI_MODEL=gemini-3.5-flash-lite
# Recommended whenever the server is reachable from other devices
DRISHTI_ACCESS_TOKEN=choose-a-long-random-password
```

For Claude, set `ANTHROPIC_API_KEY` instead. If both keys are set, Claude is used.

Notes:

- **Free-tier limits.** One voice command usually takes two or more model requests. `gemini-2.5-flash` on the free tier allows only a few requests per minute, so a lite model is recommended.
- **Without any key**, only a small set of built-in commands works (tasks, notes, relative reminders, navigation).
- **Restart the backend** after every change to `.env`.

## 4. Run the backend

### Linux / macOS

```sh
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn drishti.main:create_app --factory --host 0.0.0.0 --port 8000
```

### Windows (PowerShell)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn drishti.main:create_app --factory --host 0.0.0.0 --port 8000
```

If PowerShell blocks the activation script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

The `--factory` flag is required. Later runs only need the activate and `uvicorn` lines.

**Check it:** open http://localhost:8000/api/health. You should see `"ok": true` and, under `ai`, `"available": true` with your provider. The web app is at http://localhost:8000.

## 5. Connect your phone

Keep the backend running and open a second terminal.

Install cloudflared:

```sh
sudo pacman -S cloudflared                    # Arch Linux (or: yay -S cloudflared)
brew install cloudflared                      # macOS
winget install --id Cloudflare.cloudflared    # Windows (reopen the terminal afterwards)
```

For other systems, see the [cloudflared downloads](https://github.com/cloudflare/cloudflared/releases).

Start a tunnel:

```sh
cloudflared tunnel --url http://localhost:8000
```

It prints an address like `https://some-random-words.trycloudflare.com`. That is your **Server URL**. It works from any network.

- The address **changes every time** you restart cloudflared. Update it in the app (settings icon on the home screen).
- The address is **public**. Anyone who has it can read and change your data unless `DRISHTI_ACCESS_TOKEN` is set.

**Same Wi-Fi alternative:** use `http://<computer-ip>:8000` as the Server URL (`ip addr` on Linux, `ipconfig` on Windows). Allow port 8000 on private networks if your firewall asks.

## 6. Build and install the Android app

### One-time toolchain setup

1. Install [Flutter](https://docs.flutter.dev/get-started/install) and add its `bin` folder to your `PATH`.
2. Install Android Studio, or the Android command-line tools with an SDK.
3. On Windows, turn on Developer Mode (needed for Flutter plugins): `start ms-settings:developers`
4. Accept licences and check the setup:

```sh
flutter doctor --android-licenses
flutter doctor
```

The "Android toolchain" line must be green. Chrome and desktop toolchains are not needed.

### Build

```sh
cd mobile
flutter pub get
flutter build apk --release --no-tree-shake-icons
```

The first build downloads Gradle and Android components and can take several minutes. The APK is written to:

```
mobile/build/app/outputs/flutter-apk/app-release.apk
```

### Install

**Option A: copy the file.** Send the APK to the phone, tap it and allow installation from unknown sources.

**Option B: USB.** Enable Developer options and USB debugging on the phone, connect it, then:

```sh
# from the project root
adb install -r mobile/build/app/outputs/flutter-apk/app-release.apk
```

`adb` lives in the Android SDK's `platform-tools` folder.

The release build is signed with the **debug key** of the computer that built it. If installing fails because of a signature mismatch, uninstall the old app first (this clears its saved settings). This setup is for testing and demos, not for the Play Store.

### Develop with live reload

```sh
cd mobile
flutter run
```

## 7. First-time setup on the phone

1. Open Drishti and choose your language, name and preferences.
2. On **Server Setup**, enter the Server URL from step 5. Enter the Access Key only if you set `DRISHTI_ACCESS_TOKEN`; otherwise leave it blank. Tap **Connect**.
3. Allow **Notifications** (for alarms) and, when you first use voice, **Microphone**.
4. For the button over other apps, turn on **हर स्क्रीन पर गोला** on the home screen, allow **Display over other apps**, return to Drishti and turn the switch on again.
5. So that alarms ring reliably, set Drishti's battery usage to **Unrestricted / No restrictions**. This matters most on Xiaomi, Oppo, Vivo and Realme phones. On Android 14 or newer, also allow full-screen notifications if your phone offers that setting.

## 8. Using Drishti

Tap the floating orb. It starts listening, sends what you said to the server, speaks the reply and listens again. Turn off **जवाब के बाद फिर सुनो** for single commands. You can also type.

| Say | What happens |
|---|---|
| "note add karo sabzi laani hai" | Saves a note |
| "kal subah 8 baje dawai ka reminder laga do" | Saves a reminder and schedules an alarm on the phone |
| "roz raat 9 baje dawai yaad dilana" | Daily alarm |
| "add contact Ramesh 9876543210" | Saves a contact |
| "Ramesh ko call karo" | Asks to confirm, then opens the dialer |
| "subah 6 baje ka alarm laga do" | May open the phone's Clock app with the time filled in, for you to save |
| "aaj mere kya kaam hain" | Reads out today's items |

- **Quick buttons** in the voice panel: medicine reminder, alarm, new note, today's summary, and one-tap calling for saved contacts.
- **Confirmation:** calls, messages and deletions show **हां, करो / नहीं** buttons. You can also answer by voice.
- **Calls and messages** open the dialer or WhatsApp. You press the final call or send button.
- **Floating button over other apps:** drag it anywhere. Tapping it brings Drishti forward and starts listening.

### How reminder alarms work

The server stores the reminder. The app then schedules it with Android's alarm system, so it rings with the alarm sound until you open or dismiss the notification, even if the app is closed or the phone is offline.

The phone learns about a reminder only when the app syncs: right after a voice command, or when you open or refresh the app. A reminder created from the web app does not ring until the Android app has synced. Daily and weekly reminders repeat on their own. Other repeat patterns (hourly, monthly, yearly, every few days or weeks) schedule the next occurrence at each sync.

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| `Attribute "app" not found in module "drishti.main"` | Use `drishti.main:create_app --factory`. |
| `ModuleNotFoundError` when starting the server | Activate the virtual environment and run `pip install -r requirements.txt`. |
| Port 8000 already in use | A server is already running. Stop it, or reuse it. |
| App says it cannot reach the server | Check that the backend and cloudflared are both running, open `<Server URL>/api/health` in the phone's browser, and update the URL in the app. |
| "Access key required" or error 401 | The Access Key in the app must equal `DRISHTI_ACCESS_TOKEN`. |
| "Gemini reached its usage limit" | Wait a minute, or switch to a lite model in `.env` and restart. |
| "Gemini denied access" | Check `GEMINI_API_KEY`. |
| "Gemini could not answer (HTTP ...)" | Check the model name in `.env`, then restart the backend. |
| Microphone does not start | Allow the Microphone permission, enable the Google app / voice input, and check internet access. |
| Recognition is poor in a regional language | Choose that language during onboarding and download its offline speech pack in the phone's voice input settings. |
| No spoken reply | The server needs internet for speech. Check the media volume. The app falls back to the phone's own text-to-speech. |
| Alarm does not ring | Allow notifications, remove battery restrictions, check the alarm volume, and open the app once so it syncs. |
| Floating button disappears | Allow "Display over other apps", remove battery restrictions and turn the switch on again. |
| `cloudflared tunnel` address stopped working | Restart it and enter the new address in the app. |

For app logs, connect the phone over USB and run `flutter logs` or `adb logcat`.

---

## 10. Reference

### Environment variables

See [.env.example](.env.example). Keys are read only by the server.

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Claude for understanding and tool calling. Default model `claude-opus-5-5` at `low` effort. |
| `GEMINI_API_KEY` | Google Gemini. Default model `gemini-2.5-flash`. |
| `DRISHTI_ACCESS_TOKEN` | Password required by the API. Empty means no protection. |
| `DRISHTI_LLM_PROVIDER` | Auto-detected from the keys, `local` without keys. Set `local` to force built-in commands or `none` to disable voice understanding. |
| `DRISHTI_ANTHROPIC_MODEL`, `DRISHTI_ANTHROPIC_EFFORT`, `DRISHTI_GEMINI_MODEL` | Model tuning. |
| `DRISHTI_ANTHROPIC_FALLBACKS` | Server-side refusal fallbacks are on (`default`). Set `off` to disable. |
| `DRISHTI_DB` | SQLite path (default `data/drishti.db`). |
| `DRISHTI_TIMEZONE` | Default `Asia/Kolkata`. |
| `DRISHTI_SCHEDULER_SECONDS` | How often reminders and automations are checked (default 15). |
| `DRISHTI_WEATHER` | `0` disables the Open-Meteo weather lookup. |

### Docker (backend and web app)

```sh
cp .env.example .env    # add your key
docker compose up --build
```

The app is served on port 8000 and data lives in the `drishti-data` volume. The image build has not been verified.

### Tests

```sh
cd backend && python -m pytest -q      # backend
cd mobile && flutter test              # Android app data parsing
```

The backend suite covers date parsing, recurrence, quiet hours, tool validation, permissions, idempotency, undo, UI-schema versioning, memory, the scheduler, and integration flows such as multi-intent requests, confirmations, corrections and persistence. Cloud integration tests use a scripted model or mock transport.

### Architecture

```
mobile/lib/ (Flutter)                       backend/drishti/ (FastAPI)
 ├─ main.dart           app and routes      ├─ main.py          REST, /ws, /api/tts, static files
 ├─ app_state.dart      settings and data   ├─ agent/
 ├─ api_service.dart    REST calls          │   ├─ orchestrator.py  context → LLM → tools → reply
 ├─ voice_controller.dart listen/ask/speak  │   ├─ providers.py     Claude / Gemini / scripted (tests)
 ├─ services/alarms.dart  phone alarms      │   └─ prompts.py
 ├─ services/device.dart  native bridge     ├─ tools/builtin.py  typed tools (the registry)
 ├─ widgets/            orb and voice panel ├─ executor.py       validate → permit → confirm → execute
 └─ screens/                                ├─ scheduler.py      reminders and automations
mobile/android/.../kotlin/                  ├─ ui_schema.py      validated interface schema
 ├─ MainActivity.kt     phone intents       ├─ uiconfig.py       versioned interface history
 └─ BubbleService.kt    button over apps    ├─ memory.py         relevant-memory retrieval
web/ (PWA, no build step)                   └─ db.py             SQLite and migrations
```

**Voice pipeline.** The client turns speech into text. The Android app sends it to `POST /api/agent/turn`; the web app uses the `/ws` WebSocket and adds the current screen context. The orchestrator gathers time, pending confirmations, contacts and relevant memories, lets the model pick tools, runs them through the executor and returns a reply. The app plays it using `GET /api/tts` (Google Translate speech through `gTTS`).

**Executor.** Every action, from voice, touch or the scheduler, goes through typed validation, permission checks, confirmation for consequential tools, idempotent operation IDs, a database transaction and an action history with undo.

**Adding a capability** means writing one Pydantic input model and a handler, then decorating it with `@reg(...)` in `tools/builtin.py`.

**Adaptive UI (web app).** The home screen is a JSON layout validated against `ui_schema.py`. The AI can only produce such configs, never code, and every change is versioned.

**Database.** SQLite with versioned migrations: `users`, `contacts`, `tasks`, `reminders`, `events`, `notes`, `lists`, `list_items`, `expenses`, `memories`, `automation_rules`, `rule_fires`, `notifications`, `ui_configs`, `conversations`, `conversation_turns`, `tool_executions`, `connected_services`.

### Features

Available through the server in both clients: contacts with regional names and relationships, reminders with recurrence, tasks, calendar events, notes, shopping lists, expenses, search, calculation, weather, personal memory, automation rules and confirmation for consequential actions.

The web app additionally has touch editing, the adaptive home screen, action history and undo, permissions, data export and an offline snapshot. See [PHONE_TRYOUT.md](PHONE_TRYOUT.md) to try it on a phone.

### Known limitations

**Android app**

- Contacts, tasks, reminders and notes are view-only on screen. Add or change them by voice.
- Voice commands that change the home layout or open a screen only affect the web app.
- Automation and other server notifications are not delivered to the phone; only reminder alarms are.
- The "Large Text Mode" preference is saved but not applied yet.
- Language is chosen only during onboarding. To change it, clear the app's data or reinstall.
- Screen labels are mostly English and Hindi.
- Alarms and the floating button depend on phone maker restrictions and have not been verified across devices.

**General**

- Speech recognition quality depends on the phone or browser.
- Android Clock alarms are filled in by Drishti but saved by the user.
- Single user per server. Run it on your own computer or a private server.
- Audio is not stored. Speech replies send the reply text to Google's speech service. Conversation text is kept for 24 hours as short-term context.

### Previous prototype

The original static prototype is in `_legacy/` for reference.
