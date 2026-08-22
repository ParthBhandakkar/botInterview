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
- 🎙️ **Dual-Channel Audio Capture**: Captures both microphone (candidate's voice) and system output (interviewer's voice via WASAPI loopback using `pyaudiowpatch`) seamlessly without needing virtual audio cables or "Stereo Mix".
- ⚡ **Sub-300ms Live Transcription**: Deepgram Nova-3 WebSocket streaming provides ultra-low latency speech-to-text with continuous pause detection. Includes a Google Speech Recognition fallback mode.
- 🚀 **Blazing Fast LLM Responses**: Powered by Groq LPUs (Llama 3.3 70B / 8B Instant) running at ~500 tokens/sec for instantaneous response streaming.
- 📄 **Resume-Aware Answers**: Injects `resume.txt` into system prompts so generated responses leverage your actual background, metrics, and tech stack.
- 📸 **Vision Coding Solver (`F8`)**: Press `F8` to capture live screen coding challenges (LeetCode, HackerRank, IDEs) and generate clean Python/language solutions with time/space complexity analysis.
- ⌨️ **Global Hotkey Controls**:
  - `F7`: Toggle microphone listening state.
  - `F8`: Capture screen & solve code problem visually.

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
    F -->|Groq Llama 3 / Fallback| J(Stealth Tkinter Overlay)
    H -->|Gemma 4 / GPT-4o-mini| J
```

---

## 🛠️ Prerequisites & Setup

### 1. Requirements
- **Operating System**: Windows 10 (Build 19041+) or Windows 11 *(required for `WDA_EXCLUDEFROMCAPTURE` stealth features)*.
- **Python**: Python 3.12 recommended.

### 2. Installation

Clone the repository and install dependencies:

```bash
git clone https://github.com/ParthBhandakkar/botInterview.git
cd botInterview
pip install -r requirements.txt
```

### 3. Environment Configuration (`.env`)

Create a `.env` file in the root directory:

```env
# API Credentials
GROQ_API_KEY=your_groq_api_key_here
OPENROUTER_API_KEY=your_openrouter_api_key_here
DEEPGRAM_API_KEY=your_deepgram_api_key_here
```

### 4. Customizing Resume Context

Update `resume.txt` in the root folder with your resume, skills, work experience, and key accomplishments. The AI will ground its responses in your personal background.

---

## 🚀 Usage

Run the app via batch script or directly using Python:

### Option A: Using `run.bat`
Double-click `run.bat` or run in terminal:
```cmd
run.bat
```

### Option B: Direct Execution
```bash
python main_overlay.py
```

### Controls & Hotkeys
- **`F7`**: Toggle listening ON/OFF.
- **`F8`**: Screen Capture & Solve (solves the active coding problem on screen).
- **Window Dragging**: Left-click and drag anywhere on the overlay to reposition.
- **Resizing**: Click and drag the bottom-right corner grip.

---

## 📁 Repository Structure

```
├── audio_capture.py     # Dual mic & WASAPI system loopback audio capture
├── transcriber.py       # Deepgram Nova-3 WebSocket transcriber & Google fallback
├── llm_engine.py        # Groq LPU engine + OpenRouter vision fallback & resume parser
├── stealth_overlay.py   # Windows API Win32 stealth Tkinter UI
├── main_overlay.py      # Main application pipeline and event handlers
├── resume.txt           # Candidate background context file
├── requirements.txt     # Python package dependencies
├── run.bat              # Windows quick startup batch script
└── README.md            # Project documentation
```

---

## 🛡️ License

Distributed under the MIT License. See `LICENSE` for details.
