# 🤖 Stealth AI Interview Copilot (Interview Bot)

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)
[![Deepgram Nova-3](https://img.shields.io/badge/STT-Deepgram_Nova--3-13EF95?style=for-the-badge)](https://deepgram.com)
[![Groq Llama-3](https://img.shields.io/badge/LLM-Groq_Llama--3-F55034?style=for-the-badge)](https://groq.com)
[![OpenRouter](https://img.shields.io/badge/Vision-OpenRouter-6366F1?style=for-the-badge)](https://openrouter.ai)

An intelligent, real-time, stealth assistant designed to assist job candidates during live technical and behavioral interviews. Featuring sub-300ms speech-to-text transcription, ultra-fast LLM inference, vision-based screen problem solving, and Windows API screen-capture concealment.

---

## ✨ Features

- 🕵️‍♂️ **Stealth Overlay Protection**: Uses Windows API (`SetWindowDisplayAffinity` with `WDA_EXCLUDEFROMCAPTURE`) to make the overlay completely invisible to Zoom, Microsoft Teams, Google Meet, Discord, Slack, OBS, and screenshot software. Hidden from the taskbar and Alt-Tab window switcher.
- 🎙️ **Interviewer capture**: Overlay STT taps **Windows process loopback** (what Brave/Zoom/Teams actually play), not the XM4 mouth mic and not the stereo headphone mix. Bluetooth calls use Hands-Free, so headphone WASAPI loopback is often silence. Falls back to callback speaker loopback, then the headset mic.
- ⚡ **Sub-300ms Live Transcription**: Deepgram Nova-3 WebSocket streaming is the only overlay listen path. Set `DEEPGRAM_API_KEY`.
- 🚀 **Blazing Fast LLM Responses**: Powered by Groq LPUs (Llama 3.3 70B / 8B Instant) running at ~500 tokens/sec for instantaneous response streaming.
- 📄 **Resume-Aware Answers**: Session dialog picks `resume.txt` or a file under `Resumes/`, plus extra documents. Interview mode injects that context; Regular mode is for meetings.
- 📸 **Vision Coding Solver (`F8`)**: Captures the screen and fills the same Question / Answer / Key Steps / Code card (complexity and edge cases in Key Steps).
- 🧰 **Parakeet-style overlay**: Dark rounded bar at the top: system-audio and optional mic icons, Answer, Screenshot, Chat, Auto, red timer. Hover a button for its shortcut. Live waveform + transcript. **Conv** expands the conversation. The card is Question / * Answer / Key Steps / Code (highlighted) with Copy and Copy code. Generating streams in. **Ctrl+Shift+arrows** move the bar; ⋮ also resizes, changes opacity, Edit session, **Job workspace**, **Debrief / history**, Auto Screen, and opens the notes folder. Create Session is a reusable job workspace (job link, Calendar event, Research, CV, documents, instructions).
- 🗂️ **Reusable job workspaces**: Saved under `sessions/jobs/<id>/` (profile, posting snapshot, cited research, prep, session history). Each live run freezes a snapshot into `sessions/<stamp>-<company>/session.json` so later edits do not rewrite past evidence. `--quick` reuses the last workspace and last session defaults.
- 🔎 **Staged company research**: Review imported fields, then press **Research**. Optional `TAVILY_API_KEY` plus Groq browser-search fallback. Facts stay cited; Start anyway never blocks on a failed brief.
- 📅 **Google Calendar (optional)**: Read-only `calendar.readonly` OAuth. You supply a Desktop-app client JSON. Only names/domains are copied; participant names are researched only if you opt in. Emails never go to search providers.
- 🖥️ **Auto Screen (OFF by default)**: Event-driven capture of the foreground problem window via `PrintWindow`, then a bbox grab. F8 is the same pipeline. Images stay in memory. Overlay capture-exclusion cannot blank the problem even when the bar overlaps it.
- 🧪 **Practice + debrief**: Eight role-aware mock scenarios require candidate mic in Take mode. **End session** writes notes and opens an evidence-backed debrief. **F10** (twice) quits and leaves `debrief_pending` for Generate debrief on the next launch. Estimated trend is direction only, not a grade.
- 🧑‍💼 **Digital Avatar (`F9`)**: Additive layer. Press F9 to open the avatar window, then choose **Take interview** (avatar asks you questions) or **Give interview** (avatar answers as you from `resume.txt`). Same mic + Groq/OpenRouter. Local **dots.tts-mf** clones your voice. Idle video is your sitting clip; while speaking, **MuseTalk 1.5** lip-syncs that clip to the clone (separate `.venv-musetalk`). If either sidecar is down, speech is skipped — there is no SAPI or fake-mouth fallback. Copilot overlay, F7, and F8 stay unchanged.
- ⌨️ **Global Hotkey Controls** (suppressed so the meeting app does not see them):
  - `F2`: Answer now from the recent transcript
  - `F3`: Chat box (type a question, Enter sends)
  - `F4`: Collapse / expand overlay
  - `F6`: Toggle Auto Answer
  - `F7`: Pause or resume interviewer capture
  - `F8`: Capture screen and solve
  - `F9`: Show / hide the avatar window, or stop a running take/give session
  - `F10`: Press twice within 2s to write notes and quit
  - `Ctrl+Alt+M`: Optional mouth-mic transcript of you (not Teams mute)
  - `Ctrl+Shift+H`: Panic-hide / restore every overlay window
  - `Ctrl+Alt+Left/Right`: Previous / next answer

---

## 🏗️ Architecture

```mermaid
graph TD
    A[Interviewer Voice / System Audio] -->|WASAPI Loopback| B(Audio Capture Engine)
    C[Candidate Voice / Microphone] -->|WASAPI Input| B
    B -->|Mono 16kHz PCM| D(Deepgram Nova-3 Transcriber)
    D -->|Real-time Transcript| E(Pause & Utterance Detector)
    E -->|Trigger Prompt| F(LLM Engine)
    G[Screen Capture F8] -->|Base64 Image| H(Vision Engine / OpenRouter)
    I[resume.txt Context] --> F
    I --> H
    F -->|Groq gpt-oss-120b| J(Stealth Tkinter Overlay)
    H -->|Gemma 4 / GPT-4o-mini| J
    F -->|Avatar take/give when F9 on| K(dots.tts + MuseTalk 1.5 + Avatar Window)
    E -->|Other party speech when avatar session on| K
```

---

## 🛠️ Prerequisites & Setup

### 1. Requirements
- **Operating System**: Windows 10 (Build 19041+) or Windows 11 *(required for `WDA_EXCLUDEFROMCAPTURE` stealth features)*.
- **Python**: Python 3.11 with tkinter (project `.venv`). Python 3.12 builds without tkinter will not show the overlay.

### 2. Installation

Clone the repository and install dependencies. Use the project venv so pip does not hit the NVIDIA extra-index:

```bash
git clone https://github.com/ParthBhandakkar/botInterview.git
cd botInterview
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
setup_dots.bat
setup_musetalk.bat
.\.venv\Scripts\python.exe download_models.py
```

### 3. Environment Configuration (`.env`)

Create a `.env` file in the root directory:

```env
# API Credentials
GROQ_API_KEY=your_groq_api_key_here
OPENROUTER_API_KEY=your_openrouter_api_key_here
DEEPGRAM_API_KEY=your_deepgram_api_key_here
TAVILY_API_KEY=optional_tavily_key_for_structured_search
CANDIDATE_NAME=Ashutosh Shukla
GROQ_MODEL=openai/gpt-oss-120b
# Optional: path to a Google Desktop OAuth client JSON (else sessions/auth/google_client.json)
# GOOGLE_OAUTH_CLIENT_JSON=C:\path\to\google_client.json
```

### 4. Customizing Resume Context

Update `resume.txt` in the root folder with your resume, skills, work experience, and key accomplishments. The AI will ground its responses in your personal background.

### 5. Local face + voice (HeyGen / ElevenLabs class, on disk)

Voice: **dots.tts-mf** (Apache 2.0, 2026 Seed-TTS SOTA) in a separate `.venv-dots`. Overlay `.venv` does not install GPU torch or a second TTS. Run `python download_models.py` to store dots.tts-mf under `models/` (~5 GB). First download can take a while without a Hugging Face token.

Face: your sitting webcam photo and an 8-second idle clip in `assets/identity/` so the avatar is you at a desk. Idle playback is `sitting.avi`. While the clone is speaking, **MuseTalk 1.5** (MIT, realtime lip-sync SOTA) generates a talking face crop from that clip and pastes only the mouth band, so jaw, beard, and eyes stay the sitting frame. That runs in `.venv-musetalk`; overlay `.venv` never imports it. Enrollment no longer records leftover 3/4 stills or `talking.avi`.

```cmd
python identity_capture.py
```

A window opens with **3 steps**. You never press Stop.

1. Sit like a Zoom call (head and shoulders). Click **Take front photo now**.
2. Click to start the idle clip, wait for **3-2-1**, then hold still for 8 seconds. It stops by itself.
3. Click to start voice, wait for **3-2-1 and a beep**, then read the yellow paragraph in your normal voice. The text changes every 15 seconds for **60 seconds** total (4 paragraphs).

The clone copies your tone from this recording. It does not memorize the words you read. Re-running skips finished steps; a previous 25-second voice file is treated as incomplete so you can take the 60-second script. dots.tts uses about the first 10 seconds of `voice.wav` as an x-vector prompt (no enrollment transcript).

After weights download, create the dots sidecar venv once. Keep pip temp and cache on this drive (C: often cannot hold the 2.9 GB torch wheel):

```cmd
setup_dots.bat
setup_musetalk.bat
```

`setup_dots.bat` installs torch 2.8 + cu126, a prebuilt Windows `pynini` wheel (needed by WeTextProcessing; official pynini does not build on Windows), sidecar packages from `requirements-dots.txt`, and `dots.tts==0.3.1` with `--no-deps` so Gradio is not pulled in.

`setup_musetalk.bat` clones MuseTalk, creates `.venv-musetalk` (torch 2.4 + cu121), and downloads MuseTalk 1.5 UNet/VAE/Whisper/DWPose (~5 GB). Do not pip `requirements-dots.txt` or `requirements-musetalk.txt` into overlay `.venv`.

Then:

```cmd
python main_overlay.py --give
```

---

## 🚀 Usage

Run the app via batch script or directly using Python:

### Option A: Using `run.bat`
Double-click `run.bat` or run in terminal:
```cmd
run.bat
```

Default `run.bat` starts **no console**. Task Manager shows `Notes.exe` (a copy of venv `pythonw.exe`). Overlay title is **Notes**. Transcripts, cards, and the in-overlay Debug log still update; interviewer text is not hidden. Logs also go to `sessions/<stamp>/overlay.log`.

```cmd
run.bat console
run.bat console --quick
```

keeps a terminal (`python.exe -u`) like before.

`run.bat` / `python main_overlay.py` is stealth copilot only (F7 listen, F8 screen solve). It does **not** load dots.tts or MuseTalk. Those start only if you press **F9** and choose Take/Give, or launch with `--give`.

### Option B: Direct Execution
```bash
python main_overlay.py
python main_overlay.py --quick
python main_overlay.py --give
```

`--quick` skips Create Session and reuses `sessions/last_session.json` plus the last job workspace. `--give` starts with the avatar answering as `CANDIDATE_NAME` from `.env`.

### Job workspace, Calendar, research, and debrief

1. Create Session picks or creates a workspace. Paste a public job URL (SSRF-blocked: no localhost, private IPs, credentials, or `.local` hosts) or connect Google Calendar.
2. Review company, title, and JD. Then press **Research**. Cancel is safe; partial results resume. Research never blocks **Start overlay** or **Start anyway**.
3. Optional Calendar setup: put a Google Cloud Desktop OAuth client at `sessions/auth/google_client.json`. Scope is `calendar.readonly` only. A consent screen left in Testing mode expires refresh tokens after seven days.
4. Research budget: at most six Tavily basic searches (when `TAVILY_API_KEY` is set) plus two compact Groq synthesis calls; Groq-only fallback uses two browser-search calls plus one synthesis. News TTL is 24 hours; company/competitor facts TTL is seven days. JD/resume stages refresh when their input hash changes.
5. Coding language default: language named in the question or screen, then the workspace default, then Python.
6. Auto Screen is **OFF** unless you enable it. It fires once per coding / system-design / “look at this screen” question, dedupes by average-hash, and honors an 8s cooldown. No screenshot files are written.
7. Mock Take mode requires your mic. Wear headphones so the avatar does not hear itself. **Submit answer** sends the last candidate turn. Give mode still answers from loopback as the interviewer.
8. **End session** keeps the overlay up, generates `debrief.json` / `debrief.md` in the background, and opens Overview / Dimensions / Question review / Delivery / Transcript / Next practice. Delivery bands are withheld when there is no candidate speech. Trends show only after two comparable live sessions. **F10** twice writes notes, marks `debrief_pending` in `status.json`, and quits without mutating the frozen `session.json`.

### Controls & Hotkeys
- **`F2`**: Manual Answer from the last ~90s of interviewer speech (use this if Auto is still holding a paragraph).
- **`F3`**: Chat. Type a follow-up; Enter sends. Chat temporarily allows focus; closing Chat restores click-through so the proctored tab stays focused.
- **`F4`**: Collapse to the toolbar row.
- **`F6`**: Auto Answer on/off. The strip shows **Waiting for the interviewer to finish...** while the gate holds. A finished question (~2.2s quiet) or statement (~3.5s) fires the **full paragraph**. Hanging clauses wait ~6s. After ~7s of silence a 12+ word non-ack paragraph still fires. Late speech within 5s cancels and re-answers the merged paragraph.
- **`F7`**: Pause or resume **system/meeting** capture (laptop icon).
- **`F8`**: Screenshot solve into the Code card.
- **`F9`**: Avatar Take / Give. Mock Interview in the session dialog starts Take.
- **`Ctrl+Shift+arrows`**: Nudge the overlay.
- **`Ctrl+Alt+M`**: Optional mouth-mic transcript of **you** (logged only, never Auto Answer). Old `Ctrl+Shift+M` is migrated so Teams mute still works.
- **`Ctrl+Shift+H`**: Hide or show every overlay window.
- **`F10`**: First press arms quit; second press within 2s writes `notes.md` and exits. Live `transcript.txt` is already saving under `sessions/<stamp>-<company>/` with `[mm:ss]` timestamps.
- **Overlay**: After Start, look at the **top of the screen** for the dark bar titled Notes (not Create Session). Drag the handle, ⋮ for move/size/opacity/Edit session. Cards are Question / * Answer / Key Steps / Code, with **Regenerate / Shorter / Longer**, read-time, and a question counter. Tooltips and Edit session are capture-excluded. Clicks do not steal focus from the browser tab.

Optional: run `python identity_capture.py` once so the avatar is your sitting likeness and cloned voice. Headphones are recommended so the avatar does not hear its own voice.

---

## 📁 Repository Structure

```
├── audio_capture.py     # Dual mic & WASAPI system loopback audio capture
├── loopback_source.py   # Overlay capture: process loopback, then speaker loopback, then mic
├── process_loopback.py  # WASAPI process loopback of other apps (Brave/Zoom/Teams)
├── pcm_queue.py         # Non-blocking PCM queue so silent loopback cannot hang listen
├── transcriber.py       # Deepgram Nova-3 WebSocket transcriber
├── stt_engine.py        # Overlay listen: Deepgram Nova-3 only
├── llm_engine.py        # Groq LPU engine + OpenRouter vision fallback & resume parser
├── search_ai.py         # When spoken answers should look up current public facts
├── interview_coach.py   # Live-interview reply techniques and per-question coaching
├── answer_format.py     # Question / Answer / Key Steps / Code parser
├── overlay_card.py      # Question / Answer / Key Steps / Code rendering
├── overlay_layout.py    # Overlay prefs, pill buttons, top-bar geometry
├── overlay_ui.py        # Toolbar, transcript bar, answer panel
├── session_dialog.py    # Create Session workspace / research / start
├── session_dialog_steps.py # Details and preference frames
├── job_workspace_ui.py  # Workspace picker, research panel, mid-call tabs
├── job_profile.py / job_store.py  # Versioned workspaces and frozen snapshots
├── url_safety.py        # Public-only job/research fetch
├── calendar_source.py / calendar_dialog.py  # Read-only Google Calendar
├── company_research.py / research_*.py      # Cited dossier, cache, providers
├── prep_engine.py / question_bank.py / live_context.py
├── session_events.py    # Append-only JSONL + mock speaker routing
├── practice_engine.py / practice_dialog.py  # Eight mock scenarios
├── screen_context.py    # Event-driven PrintWindow capture
├── debrief_engine.py / debrief_window.py    # Evidence-backed debrief
├── session_editor.py    # Mid-call Edit session
├── question_gate.py     # Auto Answer paragraph hold (speech-clocked)
├── answer_context.py    # Spoken follow-up context + read-time
├── stt_keyterms.py      # Nova-3 keyterm list from session + glossary
├── session_config.py    # Session settings and resume/document loading
├── job_import.py        # Paste job URL (async via job_import_service.py)
├── session_notes.py     # transcript.txt and notes.md
├── copilot_listener.py  # Overlay capture loop
├── stealth_overlay.py   # Windows API Win32 stealth Tkinter UI
├── main_overlay.py      # Main application pipeline and event handlers
├── avatar_session.py    # Avatar interviewer turn-taking state machine
├── identity.py          # Local portrait / sitting clip / voice paths; HF weights dir
├── identity_capture.py  # Webcam enrollment UI (front + idle + 60s voice)
├── download_models.py   # Downloads dots.tts-mf into models/
├── avatar_portrait.py   # Sitting clip idle + MuseTalk frames while speaking
├── avatar_window.py     # Visible talking-head window
├── tts_engine.py        # dots.tts sidecar clone + MuseTalk; no SAPI
├── tts_sidecar.py       # Persistent dots.tts worker (.venv-dots, torch 2.8)
├── avatar_sidecar.py    # Persistent MuseTalk 1.5 worker (.venv-musetalk)
├── avatar_interviewer.py# F9 layer: reuses mic + Groq/OpenRouter, does not replace them
├── mic_source.py        # WDM-KS headset capture when WASAPI/MME is exclusive-locked
├── tests/               # Unit tests for avatar turn-taking and identity
├── resume.txt           # Candidate background context file
├── requirements.txt     # Overlay venv packages (no GPU TTS)
├── requirements-dots.txt# Sidecar venv packages for dots.tts (do not mix into overlay)
├── setup_dots.bat       # Creates .venv-dots with torch 2.8, pynini, dots.tts
├── run.bat              # Default: Notes.exe (no console). `run.bat console` keeps a terminal.
└── README.md            # Project documentation
```

---

## 🛡️ License

Distributed under the MIT License. See `LICENSE` for details.
