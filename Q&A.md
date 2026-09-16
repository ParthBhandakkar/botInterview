# Q&A

## 2026-08-23 — Local digital avatar (no SaaS)

**Q: Can we add a digital avatar that takes and gives interviews fully on its own, using only local software?**
A: Yes, as a local speech-to-speech loop plus a talking-head renderer. The current repo has capture + STT + LLM + hidden overlay only. Avatar mode needs local STT (sherpa-onnx SenseVoice), local LLM (Ollama), local TTS (Kokoro / CosyVoice / GPT-SoVITS), and a face engine (LiteAvatar or MuseTalk, or Live2D via Open-LLM-VTuber). Meeting apps then see OBS Virtual Camera + a virtual microphone.

**Q: What is the best local option if we want our own face/character, not a hosted avatar API?**
A: OpenAvatarChat + MuseTalk. Provide a short idle video of the chosen avatar; MuseTalk lip-syncs it in realtime on a CUDA GPU. LiteAvatar is the CPU-friendly first step. Open-LLM-VTuber is best if a custom Live2D model is enough.

**Q: Should this reuse the stealth overlay so the avatar can sit in a real Zoom interview undetected?**
A: No. Stealth overlay and a talking avatar are opposite features. A photoreal stand-in in a live hiring process is impersonation. Avatar mode is for mock interviews, practice, and a disclosed AI interviewer/candidate.

**Q: Interviewer vs candidate — how do both roles work locally?**
A: Same pipeline, different system prompts. Interviewer mode listens to the candidate mic, asks follow-ups, and can score. Candidate mode listens to system loopback (the other party), answers from `resume.txt`, and speaks via TTS + lip-sync. Turn-taking uses the existing pause/VAD logic.

**Q: Hardware gate?**
A: Live2D / LiteAvatar + Kokoro + an 8B Ollama model can run on a CPU laptop. Photoreal MuseTalk needs roughly an RTX 3060 12GB as a floor; ~2.2s full-loop latency is documented on RTX 4090-class hardware.

## 2026-08-23 — Add avatar as a layer, do not replace the copilot stack

**Q: Should we replace Deepgram, Groq, or the stealth overlay with a local avatar stack?**
A: No. Keep the existing copilot path. The avatar is an F9 feature that sits on top: same microphone pause detector, same Groq/OpenRouter clients via `complete_messages()`, plus local Windows SAPI TTS and a visible talking-head window.

**Q: What does the avatar do in this first layer?**
A: It gives (conducts) a mock interview. It asks questions, waits for the candidate to speak, then follows up. F7/F8 copilot behavior remains. While F9 is active, copilot auto-answers are paused so the avatar is not answering its own questions.

**Q: How do we use our own face?**
A: Place `avatar.png` next to `main_overlay.py`. The window is capturable on purpose so it can be shown in OBS. Headphones recommended so TTS is not transcribed as a candidate answer.

## 2026-08-23 — Take vs Give on the same avatar

**Q: Can I choose whether the avatar takes the interview or gives the interview?**
A: Yes. F9 opens the avatar window. **Take interview** = avatar is the interviewer (asks you). **Give interview** = avatar is the candidate (answers as you from `resume.txt` in first person). Same mic, Groq/OpenRouter, and local TTS. Stop returns to the picker so you can switch roles without closing the window.

**Q: What local stack replaces HeyGen and ElevenLabs?**
A: Face: your real sitting webcam still plus an 8-second idle clip in `assets/identity/` (the window shows you at a desk, not a cartoon). Mouth motion is limited to your face region so the body stays still. Voice: **dots.tts-mf** (Apache 2.0) is the 2026 open SOTA clone by Seed-TTS-Eval / independent August 2026 blind tests. It cannot share the overlay venv (it needs torch 2.8 and numpy 2), so it runs as `.venv-dots` + `tts_sidecar.py`. Chatterbox-Turbo was removed after that sidecar was verified; Windows SAPI is the only remaining fallback if the sidecar is down. Qwen3-TTS ranked below Chatterbox in that same blind test, so it was not used. MuseTalk 1.5 is still the practical realtime lip-sync SOTA, but it pins torch 2.0.1 / mmcv and would destroy this overlay, so the live window is not switched to it.

**Q: Why not drop MuseTalk or dots.tts into the same venv as the overlay?**
A: Overlay `.venv` is numpy 1.26 and OpenCV 4.10. dots.tts needs torch>=2.8 and numpy>=2.2. MuseTalk's documented Windows path wants torch 2.0.1 plus mmcv/mmdet/mmpose. Mixing either into overlay would break OpenCV or CUDA. Sidecar for voice; face stays the enrolled sitting loop until a separate MuseTalk environment exists.

**Q: When do I start/stop identity capture, and what do I say?**
A: `python identity_capture.py` opens a 5-step window. Front photo and left/right 3/4 stills are one click each. Idle clip and voice count down 3-2-1, then record, then stop by themselves. Voice is 60 seconds across 4 yellow paragraphs that change every 15 seconds; read whatever is on screen in your normal speaking voice. The webcam also saves `talking.avi` while you speak. Re-running skips steps whose files are already saved; a voice file shorter than 40 seconds is treated as missing so an old 25-second take gets replaced. The terminal prints the same instructions.

**Q: Why a long script if dots.tts only needs about 10 seconds?**
A: The clone prompt is page 1 plus the first ~10 seconds of `voice.wav`. Extra paragraphs do not teach vocabulary. They give a talking clip and a longer natural-speech sample for a later lip-sync upgrade. Extra minutes past about one minute do not improve the live clone.

**Q: Why does dots.tts only use 10 seconds of a 60-second enrollment?**
A: The dots.tts clone guide is to keep reference audio around 10 seconds and to pass a transcript that matches that clip. Longer audio does not improve similarity and can overflow the 500-patch generation budget (~160 seconds including the prompt). The sidecar trims `voice.wav` to 10 seconds and uses page 1 of the script.

**Q: Why setup_dots.bat instead of pip install -r requirements-dots.txt in overlay?**
A: Overlay `.venv` must stay on numpy 1.26 for OpenCV and must not get dots.tts. The sidecar also cannot use a naive pip of `dots.tts` on this machine: C: often cannot hold the 2.9 GB torch wheel, official `pynini` does not build on Windows, and `dots.tts` would pull Gradio. `setup_dots.bat` keeps pip temp/cache on the project drive, installs torch 2.8+cu126, a prebuilt Windows pynini wheel, WeTextProcessing `--no-deps`, sidecar packages, then `dots.tts==0.3.1 --no-deps`.

**Q: Why was Chatterbox-Turbo removed?**
A: After dots.tts-mf was verified on this machine (48 kHz WAV, ~11s utterance, sidecar on the 3090 Ti), keeping a second ~3 GB clone plus overlay torch 2.6 was redundant. Overlay TTS is dots.tts-mf, then Windows SAPI if the sidecar is down.

**Q: Why extra camera angles if the live avatar is a frontal sitting loop?**
A: Mixing left/right video into the idle loop would make the avatar jump poses. The live window still uses `portrait.jpg` + `sitting.avi`. Left and right 3/4 stills, plus the talking clip recorded during voice, are stored for a later MuseTalk/LivePortrait upgrade. They are cheap to capture now and unused by the mouth-warp renderer.

**Q: How does the avatar give the interview as Ashutosh?**
A: Set `CANDIDATE_NAME=Ashutosh Shukla` in `.env` and start with `--give`. You ask questions; the avatar answers in first person as Ashutosh. Replace `resume.txt` with Ashutosh's real background so the facts match the name.

**Q: Why is the avatar mouth moving but I hear no voice?**
A: The WH-1000XM4 Hands-Free mic was held open, which keeps Bluetooth in call mode so stereo headphone playback is silent. Capture now drops during thinking and TTS, each answer gets a fresh SAPI engine, and the WAV is played on the XM4 headphones.

**Q: Why were my question and the bot's answer cut off?**
A: Listen used a 3-second slice and a 2-second pause, and Groq GPT-OSS spent the 420-token budget on hidden reasoning. Questions now wait 4 seconds with a 10-second phrase window; answers use `reasoning_effort=low` and 1800 completion tokens.

**Q: Why did the avatar hear me then stop without answering?**
A: Groq retired `llama-3.3-70b-versatile` on 16 Aug 2026. The app now uses `openai/gpt-oss-120b` (override with `GROQ_MODEL` in `.env`) and tries the next model on 404.

**Q: Why did the overlay keep saying Audio Reconnecting?**
A: PyAudio could not open the default mic while NVIDIA Broadcast held exclusive WASAPI/MME access (PortAudio -9999). Capture now uses Windows WDM-KS via sounddevice and prefers the WH-1000XM4 Hands-Free mic.

## 2026-09-03 — Frame bounce, missing replies, missed questions

**Q: Why did the whole Digital Avatar frame bounce up and down while Speaking?**
A: Haar often returned a torso-sized box on the 480x560 sitting crop. The speech warp then stretched from mid-torso to the bottom of that box, so the picture pumped. Idle `sitting.avi` also kept looping at 12 fps during TTS. The live renderer now rejects oversized face hits, warps only the lip band, and freezes the idle clip while talking.

**Q: Why did I mostly see video and wait so long for a reply?**
A: Candidate answers were allowed 1800 tokens, and dots.tts defaulted to `max_generate_length=500` (~160s including the clone prompt). One turn logged 278 audio patches (~89s) before the vocoder even started. Answers are now 2–4 spoken sentences (`max_tokens=400`), TTS is clipped to ~80 words, and the sidecar caps generation at 120 patches (~30s including the 10s prompt).

**Q: Why were my questions not captured, and what is the SOTA STT path?**
A: Overlay listen was still `recognize_google` with a 10s phrase cap and a 4s pause, even though Deepgram Nova-3 and a Groq key were already in the project. Google plus XM4 Hands-Free drops phrases. Listen now streams 16 kHz PCM into Deepgram Nova-3 (utterance end ~1.2s). If Deepgram is unset, Groq `whisper-large-v3-turbo` transcribes 20s chunks. Google is last resort. Local Whisper is not used because overlay `.venv` must not import torch.

**Q: Why did the dark log overlay stay on LinkedIn after I closed the avatar?**
A: The Digital Avatar window and the stealth copilot overlay are two windows. Closing the avatar used to only hide that window; the overlay has no title bar, so it looked stuck. Closing the avatar (X) now quits the overlay as well. F9 still hides the avatar and keeps copilot. F10 quits. Right-click on the overlay does not quit.

**Q: Deepgram heard me, Groq answered, but the voice was cut off / felt wrong?**
A: Capture and the LLM were fine. dots.tts `max_generate_length` is prompt + answer. The 10s clone clip uses ~62 patches, so a cap of 120 left ~9s of speech (`audio_seconds=9.120` twice in the 3 Sep 22:42 log), which truncated "tell me about yourself" and stretched a short apology to the same 9s. The ceiling is 256 patches. Give-mode waits until the sidecar is ready before listening.

**Q: Why did the avatar first speak my enrollment script, then take ~40s after I asked a question?**
A: Continuation cloning concatenates the page-1 transcript (`The beige hue... Stella...`) with the answer and then fills the whole patch budget. The 3 Sep 23:29 Hello turn used 193 payload patches / 30.88s of audio and 40.8s of GPU (`rtf=1.32`). That replays the old 10s take, then rambles. Clone is now x-vector only (timbre from `voice_dots_prompt.wav`, no prompt transcript) and each request sizes the decode to the answer length so a Hello is not a 31s job.

## 2026-09-04 — Delay after the question, TTS tags, prerecorded face

**Q: Why did it still take ~26s after I said Hello before I heard a reply?**
A: The 4 Sep 00:08 log is decode, not hearing. Deepgram captured Hello immediately. Groq then wrote a full bio, and dots.tts `runtime.generate()` plus `winsound` waited for all 19.36s of audio (26.36s GPU, RTF 1.36) before any sound. Speech now flushes each complete sentence to TTS while the LLM is still going, and the sidecar uses `generate_stream` so the headset gets PCM as soon as the vocoder emits a chunk. A greeting is prompted as one short sentence so that first job is small. Sidecar load still happens once at startup; a silent "Hi." warmup caches the clone so the first user turn does not pay prompt-load again.

**Q: Why did TTS speak expression tags / odd punctuation from the LLM?**
A: `openai/gpt-oss-120b` streams Harmony channel tags, markdown, and curly punctuation in `delta.content` (and reasoning on a separate field). Those strings were forwarded into dots.tts. Chat content is now taken from `content` only; `speech_text.strip_speech_markup` removes `<|...|>`, stage directions, and analysis-channel leftovers before any sentence is spoken.

**Q: Is the Digital Avatar a live clone, or a prerecorded clip?**
A: Idle is still your enrolled `sitting.avi` loop. It is not MuseTalk and not a continuously generated 3D/NeRF face. While speaking, that sitting frame stays frozen and only the lip band is warped from the live speech envelope. `talking.avi` is not pasted on top. A photoreal neural talking-head would be a separate MuseTalk sidecar (different torch/mmcv, extra weights). That is not in this overlay venv and is not claimed here.

**Q: Why did the clone speak, then switch to a robot voice?**
A: The 4 Sep 00:36 log streamed the first sentence with dots.tts, then the next sentence contained a lone UTF-16 surrogate (`\udc90`, typical when gpt-oss splits a special character across tokens). Writing that to the sidecar failed twice (`utf-8 codec can't encode`), and overlay TTS fell back to Windows SAPI (227 KB). Surrogates and unicode dashes are now stripped before TTS. If the clone sidecar is running, a bad sentence is skipped instead of switching to SAPI.

**Q: Why were talking frames jumpy?**
A: Viseme lookup sorted all `talking.avi` frames by mouth openness, so consecutive audio chunks could pick frames from different seconds of the recording and the whole head jumped. Pasting a mouth rectangle from those frames onto sitting.avi then showed a visible cutout (4 Sep 00:56 screenshot). Speaking now freezes the sitting frame and only warps its lip band.

**Q: Why did the voice sound like cut-out words?**
A: dots.tts on this GPU runs at RTF ~1.7–1.9. Playing PCM as each vocoder chunk arrived inserted silence whenever decode lagged. Sentence-split TTS also ran a new 11s GPU job per sentence, so the second line started after a gap. A turn is now one clone job; chunks are collected, then played as one buffer. First sound waits for that job to finish, but the sentence is continuous.

**Q: Can HeyGen HyperFrames (`O:\D temp\hyperframes`) drive the live Digital Avatar?**
A: No. HyperFrames is an offline HTML/GSAP-to-MP4 producer (Chrome BeginFrame + FFmpeg). Its `talking-head-recut` skill plays an existing interview clip **untouched** and layers titles/lower-thirds. Frames are a paused timeline seeked one frame at a time, which cannot do live lip-sync or a realtime clone. Keep it out of overlay `.venv`. Optional later use: package a *recorded* mock interview as a designed MP4.

## 2026-09-04 — Real live clone instead of a fake lip band

**Q: Why did the live avatar look like a cutout on the lower face?**
A: That was not a talking-head model. Overlay OpenCV stretched or pasted a mouth rectangle onto `sitting.avi`. Haar’s box and `talking.avi` never share a crop, so you saw a foreign patch on the nose/cheek.

**Q: What open-source SOTA is used for the live face now?**
A: **MuseTalk 1.5** (TMElyralab, MIT). It is the practical 2026 realtime lip-sync SOTA: single-step latent inpainting, 30fps+ on a V100, ~8GB, takes your sitting video plus new audio. LatentSync 1.6 looks sharper at 512² but is not a live conversational budget (~18GB, seconds-to-minutes per clip). Ditto (Ant Group) is realtime from a still but wants TensorRT and synthesizes head motion rather than re-dubbing `sitting.avi`. OpenAvatarChat is a full WebRTC chat stack; we reused its ONNX DWPose trick so Windows never installs mmcv, and kept overlay STT/LLM/TTS. LiveTalking is another MuseTalk host; we did not replace this copilot with it.

**Q: Why a third venv?**
A: Overlay `.venv` is numpy 1.26 / OpenCV 4.10 and must not import torch. `.venv-dots` is torch 2.8 + dots.tts. MuseTalk wants its own torch/diffusers/whisper stack. Mixing any of those three breaks the others. Run `setup_musetalk.bat` once (clones `vendor/MuseTalk`, installs `.venv-musetalk`, downloads ~5GB of UNet/VAE/Whisper/DWPose). Then F10 and relaunch `--give`.

**Q: Is this a full HeyGen-class neural clone?**
A: Voice is dots.tts-mf (cloned timbre). Face is MuseTalk re-dubbing your enrolled sitting clip: the body stays that recording, the face region is inpainted to the new audio and blended with a face-parse mask (not a hard rectangle). It is not MuseV / LivePortrait / Gaussian full-body generation. Idle is still `sitting.avi`. First sound of a turn still waits for MeanFlow, then MuseTalk renders the clip, then audio+frames play together.

## 2026-09-04 — SOTA only, no fallbacks

**Q: Which engines stay, and what was deleted?**
A: Keep Deepgram Nova-3 (listen), Groq `openai/gpt-oss-120b` (chat), OpenRouter (F8 vision only), dots.tts-mf (voice), MuseTalk 1.5 (lips). Deleted Windows SAPI, Google STT, Groq Whisper STT, Haar lip-warp / viseme paste, leftover 3/4 and `talking.avi` enrollment steps, and duplicate MuseTalk VAE/whisper `.bin` weights (safetensors stay). If Deepgram, dots, or MuseTalk is missing, that path errors or skips — it does not fall back to a worse engine.

**Q: Why keep MuseTalk whisper-tiny if STT is Deepgram?**
A: MuseTalk’s audio encoder is not a second question-capture model. It is required to drive lip latents from the cloned WAV. Overlay `.venv` still never imports it.

**Q: Why did Give mode hear Hello, write an answer, then skip speech?**
A: MuseTalk was still preparing `sitting.avi` when S3FD FaceAlignment printed `cuda start` on stdout. The overlay treated that as a failed ready JSON line, killed the sidecar, then skipped TTS because both dots and MuseTalk are required. Handshake now skips non-JSON stdout; the sidecar sends JSON only on the real stdout.

**Q: Why did the avatar look like a frozen sitting clip at launch?**
A: `--give` opened the window and immediately looped `sitting.avi` while dots.tts-mf and MuseTalk were still loading. The live canvas now stays on "Loading clone" until both sidecars are ready, then the sitting loop starts.

**Q: Why did moving the mouth change the whole face, and why was the reply so slow?**
A: MuseTalk inpaints a full 256² face crop, then a jaw-mode mask with expand 1.5 pasted most of the lower face (beard, jaw, sometimes eyes). The blend is now a mouth band only, with a tighter crop, and the avatar cache tag `mouthv2` forces a one-time re-prepare. Latency was dots.tts (~7s, RTF>1) plus a full MuseTalk clip before any sound, then a second Hello because the XM4 mic reopened while lips were still rendering. The mic now stays closed for in-flight TTS/lips; MuseTalk prepare uses 48 frames (no ping-pong double) and infer uses batch 16 at 20 fps. First sound still waits for MeanFlow then lips — it is faster, not instant.

**Q: Why does cloned voice still not sound exactly like me?**
A: Continuation cloning (enrollment transcript + answer) replayed the Stella/beige take first. The live clone is x-vector only: timbre from `voice_dots_prompt.wav`, no prompt transcript. That avoids speaking the old script, but it is a weaker identity match than continuation. Overlapping a second Hello on top of a still-rendering turn also made the voice sound wrong. Ask once after `MuseTalk 1.5 ready`, then wait until audio and lips finish.

**Q: I ran run.bat / overlay without F9 or --give. Why did MuseTalk and dots.tts start?**
A: Overlay construction used to create `TTSEngine` immediately, and that worker loaded both GPU sidecars so F9 would be warm. That is not needed for F7/F8 copilot. Sidecars now start only when you press F9 and choose Take/Give, or launch with `--give`. F10 and relaunch `run.bat` to get overlay-only.

**Q: Do I press F7 for every interview question?**
A: No. Overlay listen starts ON at launch and stays on. It captures the interviewer from meeting-app playback (process loopback). After each spoken question, pause about a second; Deepgram ends the utterance and a written answer appears. F7 only pauses or resumes capture. F8 is still a press when the question is on screen.

**Q: How does the overlay know my background (LinkedIn / LinkAgent)?**
A: `resume.txt` is the only grounding file. It was rebuilt from your LinkedIn profile `linkedin.com/in/ashutosh-shukla-261676250` (the short `/in/ashutosh-shukla` URL is a different person at NetApp), `github.com/AshutoshBuilds`, and `Resumes/Ashutosh_Shukla_Resume.pdf`. Spoken answers now inject that resume through Groq. GitHub forks are not treated as your shipped products. Shark Tank India S1 is stored as a pitch that did not get a deal. Restart the overlay after resume edits.

**Q: Why did the overlay say Failed stealth overlay while Deepgram still connected?**
A: Listen was fine. `main_overlay.py` called `user32.SetWindowDisplayAffinity` and `WDA_EXCLUDEFROMCAPTURE` without defining them, so stealth crashed with a NameError. Copilot kept running in a visible-to-capture window. The live overlay now reuses the HWND walk and capture-exclusion flags from `stealth_overlay.py`. Restart; you should see `[STEALTH] Overlay hidden from Zoom/Teams capture.` instead of that error.

**Q: Deepgram connected but interviewer questions never produced [Hearing] or an answer. Was audio broken?**
A: Connected only means the WebSocket is up. The overlay was capturing the XM4 Hands-Free **microphone** (your mouth), while Zoom/Teams/Meet speech is playback from the meeting app. After switching to headphone WASAPI loopback, Brave WebRTC still played through Bluetooth Hands-Free, so the stereo `Headphones (WH-1000XM4) [Loopback]` mix was all zeros and a blocking `read()` waited forever (no silence warning either). Capture now uses Windows process loopback of other apps (Brave/Zoom/Teams). Restart `run.bat` and look for `Process: meeting apps [process loopback]`.

**Q: Process loopback connected and Deepgram connected, but still no [Hearing] while the interviewer spoke.**
A: Capture was fine. `should_ignore_mic()` treated overlay IDLE as "ignore" because it only allowed the avatar LISTENING phase. Overlay copilot never uses that phase, so the listen loop skipped every audio chunk and never sent PCM to Deepgram (and never logged silence). Ignore now applies only while the avatar is THINKING or SPEAKING. Restart; you should see `[Hearing]` then a transcript.

**Q: The overlay answered Hello with a resume dump I could not read aloud, and a right-click quit the app.**
A: The copilot prompt asked for bullet talking points and told the model never to say "I", so gpt-oss dumped the CV. Answers are now first-person spoken sentences shown as `[Say]: ...` after the full reply is cleaned. Right-click no longer quits; use F10.

**Q: Interviewer is speaking in my XM4 headset but headphone loopback stays silent.**
A: During a call the XM4 switches to Hands-Free. You hear the interviewer on that SCO path; WASAPI loopback of stereo Headphones stays silent. Process loopback records what Brave/Zoom/Teams render, independent of which Bluetooth profile is the output device. The log should say `Process: meeting apps [process loopback]`, not `Loopback: Headphones`.

## 2026-09-11 — Better spoken answers, on-demand web search

**Q: Answers still sound stiff or thin. Is that the LLM?**
A: Mostly the prompt and the old 220-token / 80-word cap, not a bad model. Overlay still uses Groq `openai/gpt-oss-120b`. The copilot now asks for first-person contractions, a bit of feeling in the wording, and `...` beats you can pause on while reading `[Say]:`. Greetings stay short; STAR/tech answers can run to about 110 words.

**Q: When does it search the internet?**
A: For current public facts, and also for company-fit, why-hire-you, salary, and "do you have questions for us" so the spoken line can use one concrete fact or a sharp question. Greetings and resume stories stay resume-only. Search is Groq's built-in `browser_search` on gpt-oss. If that tool is unavailable, it answers from the resume and logs that lookup failed.

**Q: Why `...` instead of [pause] or [smile]?**
A: Bracket tags are stripped before display/TTS, so they would vanish. Ellipses survive cleanup and are easy to read aloud. Do not add theatrical um/uh.

**Q: Can the copilot use real interview techniques, not just the resume?**
A: Yes. Each turn is classified (intro, STAR story, weakness, why-us, salary, closing, and so on) and the model gets unspoken coach notes plus a fixed craft guide: lead with the answer, one proof, stop. It must not say "STAR" or "according to interview blogs" out loud. Company-fit and closing turns may search so the proof or the question you ask is specific.

## 2026-09-11 — Parakeet-style overlay (no extra app)

**Q: Do we need a ParakeetAI desktop/browser app?**
A: No. The same session setup, toolbar, transcript bar, answer cards, screenshot solve, chat, auto/manual answer, timer, and notes live in this stealth Tk overlay. There is no account, credit meter, or hosted dashboard. Job context is local JSON plus `sessions/`.

**Q: Why did "Okay. Then tell me how" dump a resume story?**
A: Auto Answer used to fire on every Deepgram final. Fragments now wait and merge (`tell me how` + `reverse a binary tree`). Short junk like `in leg?` is held. Press **F2** if you want an answer immediately from the recent window.

**Q: Where do notes go?**
A: `sessions/<YYYYMMDD-HHMM>-<company>/transcript.txt` is appended live. F10 or ⋮ End session writes `notes.md` (key points, questions, how you answered, action items).

**Q: run.bat sits on a blank prompt with no overlay.**
A: That was the Create Session dialog attached to a hidden Tk root, so the window never mapped and Python waited forever. The dialog is now the visible window. Ctrl+C the stuck run, then `.\run.bat` again. You should see `Create Session is open` in the terminal and a Create Session window. Click Start overlay or Skip. `--quick` skips the dialog.

**Q: Why did Create Session look like a gray Tk form, and where is the Parakeet overlay?**
A: Create Session is **setup only** (job link, CV, documents). It is not the stealth overlay and is not shown during the call. After Start overlay, the copilot is a **dark rounded bar at the top of the screen** with Answer, Screenshot, Chat, Auto, Listen, and the timer. The answer card expands under that bar when a question is answered. Documents stay in Create Session.

**Q: Why did the overlay vanish after Digital Avatar closed?**
A: Closing the avatar window used to quit the whole copilot. It now only hides the avatar. F10 still ends the session. Practice with avatar / F9 opens Digital Avatar; Start overlay does not.

**Q: What Parakeet pieces did we still skip?**
A: No hosted app, login, credits, Apply Agent, phone/Google Voice, or background "auto-detect meetings" daemon. Those are their product, not this overlay. Everything you use **during a call** is here: setup, instructions, languages, Auto/manual Answer, Screenshot, Chat, transcript, conversation, notes, move/resize, stealth.

**Q: Why is my mic off by default?**
A: The copilot hears the interviewer from meeting-app process loopback (laptop icon / F7). Turning on the mouth mic (`Ctrl+Alt+M`) can put the XM4 into Hands-Free and mute headphones. It only logs what you say; it never Auto Answers you. Saved `Ctrl+Shift+M` bindings are migrated so Teams mute still works.

## 2026-09-12 — Full paragraph Auto Answer and session save

**Q: When the interviewer pauses 1-2 seconds mid-paragraph, does Auto Answer on the last clause or the full paragraph?**
A: The full paragraph. Deepgram used to cut a final after ~1.2s, and the gate would fire as soon as a clause looked complete. Capture now waits ~3s of silence before a transcript final, and Auto Answer waits another ~3.5s with no new speech, then answers **everything since the last card** (not just the last fragment). Thanks / "that's helpful" / protocol lines are skipped. F2 still answers the recent window immediately.

**Q: Where is a session saved? Did the MicroOne / Zara run save?**
A: Live `transcript.txt` is appended the whole call at `sessions/<YYYYMMDD-HHMM>-<company>/` (Create Session company, or `session` if blank). The 12 Sep 2026 Zara run is `sessions/20260912-2325-session/transcript.txt`. F10 / End session writes `notes.md` next to it. If Groq notes hit the 8k token cap, notes.md is still written from the transcript. The overlay prints the live path on Start.

## 2026-09-16 — Live-call speed, follow-ups, and stealth

**Q: Why 2.2 / 3.5 / 6 / 7 second holds instead of one number?**
A: The interviewer is often still talking during Deepgram's ~1.5s sentence cut. The gate now starts the clock from the last interim audio, not the last final. A finished `?` can fire in ~2.2s; a complete statement waits ~3.5s; a comma / "for example" / hanging word waits ~6s; after ~7s any 12+ word non-ack paragraph still fires so we do not stall. If she continues within 5s of a fire, the in-flight LLM is cancelled and the merged paragraph is re-answered.

**Q: Will hiding the black terminal hide interviewer text and answers?**
A: No. Default `run.bat` uses `Notes.exe` (pythonw) so Task Manager does not show `python.exe` and there is no console. The overlay strip, Conv, cards, and Debug log still show the same lines. They are also appended to `sessions/<stamp>/overlay.log`. `run.bat console` brings the old terminal back.

**Q: Why WS_EX_NOACTIVATE, and why can Chat still type?**
A: Clicking Answer / pills must not blur a proctored browser tab. The root overlay is no-activate. Opening Chat clears that flag and focuses the entry; closing Chat restores it. Hover tips and Edit session are capture-excluded like the root; a 5s timer re-applies affinity if Windows drops it. The talking-head avatar window stays capturable on purpose (OBS / second monitor).

## 2026-09-16 — World-class interview lifecycle

**Q: Do we overwrite one session, or keep reusable job workspaces?**
A: Reusable local workspaces under `sessions/jobs/<profile-id>/`. Each call freezes `session.json` in that run's folder. Later Research or JD edits do not change past debriefs. Session-folder listings skip `jobs/`, `auth/`, and `last_session.json`.

**Q: When does Research run?**
A: After you review imported fields and press Research. It never auto-starts from a paste and never blocks Start anyway. Partial 413/429 results are saved and resumed. Unsupported claims stay `unknown`; inferred interview patterns are labeled separately from verified facts.

**Q: Tavily or Groq?**
A: Tavily is optional via `TAVILY_API_KEY` (stdlib POST, no SDK). Missing or empty Tavily results fall back to Groq `browser_search`. Budget: six Tavily basic searches plus two compact synthesis calls, or two Groq browser-search calls plus one synthesis. Resume text is not sent to Tavily. LinkedIn is not scraped.

**Q: How does Calendar stay private?**
A: Installed-app OAuth with `calendar.readonly` only. You supply `sessions/auth/google_client.json` (or `GOOGLE_OAUTH_CLIENT_JSON`). Tokens stay under gitignored `sessions/auth/`. Only summary, time, description, display names, and company domains are copied. Attendee emails are never persisted into research artifacts or sent to providers. Each name has an opt-in checkbox before it is queried. Testing-mode consent screens expire refresh tokens after seven days.

**Q: Why is Auto Screen off, and how is the problem captured?**
A: Automatic capture is event-driven and default OFF so a live coding pad is not read unless you ask. When ON (or F8), we `PrintWindow` the foreground HWND so the capture-excluded overlay cannot punch a hole in the problem, then fall back to `ImageGrab.grab(bbox)`. If the foreground window is ours, we use the previously active window, then the overlay's monitor. Pixels are ephemeral; only hash/size/status are logged.

**Q: Mock mic vs live mic?**
A: Take-mode practice requires candidate mic; the self-mic is ignored while the avatar is thinking or speaking. Live candidate transcription stays optional and OFF by default. In Take mode, self-mic lines are `Candidate` and feed the avatar. In Give mode, loopback feeds the avatar as Interviewer; the human's answers are never labeled Interviewer.

**Q: How should I read the debrief score?**
A: Clarity / Structure / Specificity / Relevance / Role Depth are evidence-backed bands with transcript quotes. The 0–100 value is an **estimated trend** for direction across sessions, not a calibrated grade. Live sessions without candidate speech emit `not_enough_evidence` and withhold delivery scores. Trends appear only after two comparable live sessions. End session generates in the background; F10 leaves `debrief_pending` for Generate debrief later.

**Q: Residual URL risk?**
A: `url_safety.py` resolves A/AAAA, rejects private/metadata/localhost/credentialed/`.local` hosts, re-validates each of at most three redirects, caps 2 MB / 12s, and accepts HTML/text only. The remaining resolve-then-connect window is an accepted DNS-rebinding TOCTOU; we do not raw-socket pin.













