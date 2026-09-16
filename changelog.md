[IST 23-Aug-2026 12:05:00] - Documented local-only digital avatar upgrade path: OpenAvatarChat/MuseTalk for photoreal talking heads, Open-LLM-VTuber for Live2D, and SenseVoice + Ollama + Kokoro to replace Deepgram/Groq for autonomous mock interviewer and candidate modes.
[IST 23-Aug-2026 12:35:00] - Added Avatar Interviewer as an F9 layer on top of the existing overlay: local Windows TTS talking-head window reuses the current mic pause-detection loop and Groq/OpenRouter. Copilot answers, F7, and F8 are unchanged; copilot auto-answers only pause while the avatar session is running.
[IST 23-Aug-2026 12:45:00] - Avatar window now lets you choose Take interview (avatar asks) or Give interview (avatar answers from resume.txt). F9 opens the picker instead of auto-starting the interviewer.
[IST 23-Aug-2026 13:20:00] - Added --give launch flag so the tool can start with the avatar already in candidate mode (human takes the interview).
[IST 23-Aug-2026 13:28:00] - Created project .venv (Python 3.11 + tkinter) and pointed run.bat at it so the overlay can start without the system NVIDIA pip extra-index.
[IST 23-Aug-2026 13:30:00] - Mapped pyaudiowpatch as pyaudio so SpeechRecognition can open the microphone in the project venv.
[IST 23-Aug-2026 13:35:00] - Closing the avatar window no longer leaves a stuck overlay: F10 or right-click quits the app; microphone cleanup no longer crashes on a missing stream.
[IST 27-Aug-2026 00:30:00] - Give-interview mode now speaks as CANDIDATE_NAME (default Ashutosh) even if resume.txt still has another person's header.
[IST 27-Aug-2026 00:36:00] - Microphone open failures are no longer swallowed by SpeechRecognition 3.17; only one overlay instance can hold the mic.
[IST 27-Aug-2026 00:48:00] - Give-interview capture now uses WDM-KS (sounddevice) so the WH-1000XM4 headset mic works while NVIDIA Broadcast holds exclusive WASAPI/MME.
[IST 27-Aug-2026 00:55:00] - Groq chat now uses openai/gpt-oss-120b (Llama 3.3 70B was retired 16 Aug 2026) and skips 404/retired model IDs instead of aborting the avatar turn.
[IST 27-Aug-2026 01:02:00] - Avatar voice now plays a WAV on the XM4 headphones after releasing the Hands-Free mic; questions wait 4s; Groq gpt-oss uses low reasoning and a larger completion budget so answers are not cut off.
[IST 27-Aug-2026 01:12:00] - TTS now builds a new SAPI engine per answer and drops the XM4 mic while thinking, so the second question is audible instead of hanging after the first WAV.
[IST 27-Aug-2026 01:25:00] - Local HeyGen-style identity: sitting webcam portrait plus Chatterbox-Turbo voice clone (ElevenLabs-class, weights in models/). Cartoon mouth overlay removed so the face stays yours.
[IST 03-Sep-2026 11:15:00] - Identity enrollment is a 3-step window with 3-2-1 countdowns, a read-aloud voice script, and on-screen plus terminal instructions; clip and voice stop by themselves.
[IST 03-Sep-2026 11:22:00] - Voice enrollment is 25 seconds (the 10s read was too short) and no longer crashes on the headset mic row from best_input_device(). Re-running the wizard skips steps already saved.
[IST 03-Sep-2026 11:50:00] - Voice clone primary path is dots.tts-mf (Apache 2.0 SOTA) in a separate .venv-dots sidecar so overlay torch 2.6 / numpy 1.26 stay intact; Chatterbox-Turbo remains fallback. Live face is still the sitting idle loop because MuseTalk cannot share this venv.
[IST 03-Sep-2026 12:06:14] - Installed .venv-dots (torch 2.8.0+cu126 on the 3090 Ti), Windows pynini + WeTextProcessing, and dots.tts-mf weights (~5.2 GB) under models/. Overlay TTS prefers the sidecar; clone prompt is the first 10s of voice.wav plus page 1 of the enrollment script.
[IST 03-Sep-2026 12:12:00] - Removed Chatterbox-Turbo after verifying dots.tts-mf (48 kHz, 11.2s WAV). Overlay TTS is dots sidecar then SAPI; overlay no longer ships a second TTS or GPU torch.
[IST 03-Sep-2026 12:40:01] - Give-mode listen now uses Deepgram Nova-3 (Groq Whisper fallback) instead of Google; speech warp is mouth-only so the torso no longer bounces; dots.tts is capped so answers are spoken length, not 90-second monologues.
[IST 03-Sep-2026 13:21:04] - Closing the Digital Avatar window now quits the stealth overlay too, so the dark log box cannot stay on screen after the avatar is closed.
[IST 03-Sep-2026 23:13:35] - dots.tts generate budget is 256 patches so a cloned answer is not cut to 9s after the 10s prompt; Give-mode waits for the sidecar before listening.
[IST 03-Sep-2026 23:32:00] - Voice clone is x-vector only so the enrollment script is not spoken first; each TTS request is sized to the answer instead of filling 31s / ~40s of GPU.
[IST 04-Sep-2026 00:35:00] - Avatar speech starts on the first spoken sentence: LLM markup/Harmony tags are stripped before TTS, greetings stay one sentence, dots.tts streams PCM to the headset instead of waiting for a full WAV, and talking.avi mouth frames follow the live audio envelope.
[IST 04-Sep-2026 00:41:32] - Cloned voice no longer falls back to Windows SAPI when a streamed sentence has a broken Unicode surrogate; TTS text is UTF-8-safe. Talking video keeps the sitting pose and crossfades only the mouth, so viseme frames do not teleport.
[IST 04-Sep-2026 01:20:00] - Live face is MuseTalk 1.5 in a third sidecar (.venv-musetalk). Overlay no longer warps a lip band; cloned audio drives a neural inpainting of the enrolled sitting clip. Voice stays dots.tts-mf.
[IST 04-Sep-2026 01:50:00] - SOTA-only stack: Deepgram Nova-3, Groq gpt-oss-120b, OpenRouter vision, dots.tts-mf, MuseTalk 1.5. Removed SAPI, Google/Groq Whisper STT, fake lip-warp, extra enrollment stills/talking clip, and duplicate MuseTalk .bin weights.
[IST 04-Sep-2026 11:50:00] - MuseTalk ready handshake ignores vendor stdout (FaceAlignment prints "cuda start"), so the sidecar is no longer killed before lips and cloned speech start.
[IST 04-Sep-2026 11:55:00] - Avatar sitting video stays on a loading canvas until dots.tts-mf and MuseTalk 1.5 are both ready, so Give mode does not loop idle sitting.avi during sidecar startup.
[IST 04-Sep-2026 12:04:02] - Give-mode keeps the mic closed while dots.tts and MuseTalk are still rendering (pending count), MuseTalk paste is limited to a mouth band so jaw/beard/eyes stay the sitting frame, and lip-sync uses fewer cached frames plus a larger UNet batch.
[IST 06-Sep-2026 11:36:00] - Overlay-only launch (run.bat / main_overlay.py) no longer starts dots.tts or MuseTalk. Those GPU sidecars load only on F9 Take/Give or --give.
[IST 08-Sep-2026 22:59:00] - Overlay copilot starts listening on launch and keeps answering after each pause; F7 only mutes, it is not required per question.
[IST 08-Sep-2026 23:10:00] - Copilot resume is Ashutosh Shukla from LinkedIn (ashutosh-shukla-261676250), GitHub AshutoshBuilds, and Resumes/Ashutosh_Shukla_Resume.pdf. Spoken overlay answers now use that resume via Groq instead of a generic OpenRouter prompt.
[IST 11-Sep-2026 13:46:00] - Overlay stealth no longer NameErrors: WDA_EXCLUDEFROMCAPTURE and user32 HWND walk are applied, so Zoom/Teams hide is attempted instead of a silent Failed stealth overlay.
[IST 11-Sep-2026 14:15:00] - Overlay listen captures interviewer audio from WASAPI headphone loopback instead of the XM4 Hands-Free mouth mic, and warns if that stream stays silent.
[IST 11-Sep-2026 16:05:00] - Overlay listen uses Windows process loopback of meeting apps because XM4 Hands-Free calls leave stereo headphone WASAPI loopback silent and a blocking read hung the STT thread.
[IST 11-Sep-2026 16:10:00] - Process loopback no longer NameErrors on missing c_wchar_p, so the overlay does not silently fall back to the mute XM4 headphone mix.
[IST 11-Sep-2026 16:15:00] - Overlay copilot hears the interviewer while the avatar is idle. should_ignore_mic only drops capture during avatar THINKING/SPEAKING, so Deepgram is no longer skipped after process loopback connects.
[IST 11-Sep-2026 16:20:00] - Overlay answers are first-person spoken sentences the candidate can read aloud; right-click no longer quits (F10 still does).
[IST 11-Sep-2026 16:25:00] - Overlay is 920x440 at 70% opacity with larger answer text so spoken replies are easier to read.
[IST 11-Sep-2026 16:28:00] - Overlay darkened to 80% opacity. Spoken answers use a warmer prompt with read-aloud pauses, and Groq gpt-oss looks up the web only when the question needs current facts.
[IST 11-Sep-2026 16:36:00] - Overlay answers now follow live-interview craft (lead with the answer, mini STAR, closing questions). Web search also runs for why-us, hire-me, salary, and "any questions for us".
[IST 11-Sep-2026 17:55:00] - Create Session is a visible Tk window (not a child of a hidden root), so run.bat no longer hangs with a blank terminal.
[IST 11-Sep-2026 18:15:00] - Live overlay is a dark top-of-screen Parakeet-style bar (Answer / Screenshot / Chat / Auto / Listen). Create Session stays a normal setup window; documents are not on the call overlay. Closing Digital Avatar no longer quits the copilot.
[IST 13-Sep-2026 00:10:00] - Auto Answer now waits for the interviewer's full paragraph (~3s STT pause, then ~3.5s gate) instead of the last clause after a 1-2s breath. Live transcript was already saving under sessions/; F10 always writes notes.md even when Groq hits the token cap, and Groq tool misses reuse the card in failed_generation.
[IST 16-Sep-2026 01:34:02] - Live-call + stealth upgrade: gate hold is speech-clocked (2.2/3.5/6s) with late-continuation re-answer; spoken cards get last interviewer lines plus last card; case/tooling kinds; Nova-3 keyterms; Waiting/Answering strip with read-time and Regenerate/Shorter/Longer; 3200-token prompt budget with compact 413 retry; capture-exclude + no-activate on chrome; Notes.exe launcher; F10 double-press and Ctrl+Shift+H panic hide; [mm:ss] transcript stamps.
[IST 16-Sep-2026 03:14:31] - Interview lifecycle: reusable job workspaces with frozen session snapshots; SSRF-safe async job import; optional read-only Google Calendar; staged cited research (Tavily + Groq fallback, cache/TTLs/partial resume); resume-JD fit and local question bank; compact live grounding and coding-language defaults; append-only session events with correct Take/Give speaker routing; eight mock scenarios with required Take-mode mic; default-off PrintWindow Auto Screen; evidence-backed debrief (End session opens it, F10 leaves debrief_pending). Overlay .venv stays torch-free.











