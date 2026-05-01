import os
import threading
import tkinter as tk
import ctypes
import queue
from ctypes import wintypes
from dotenv import load_dotenv
import base64
from io import BytesIO
import keyboard
from PIL import ImageGrab
import time

import openai 
import speech_recognition as sr
import pyaudiowpatch as p_audio  # Used natively for WASAPI


# Load environment variables
load_dotenv()

# Set up OpenRouter API client
client = openai.OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.getenv("OPENROUTER_API_KEY", "your_openrouter_api_key"),
)

# Windows API Constants for hiding from screen capture
WDA_NONE = 0
WDA_MONITOR = 1
class LoopbackMicrophone(sr.Microphone):
    """A custom Microphone that forces loopback properties for PyAudioWPatch"""
    def __init__(self, device_index=None, sample_rate=None, chunk_size=1024):
        super().__init__(device_index=device_index, sample_rate=sample_rate, chunk_size=chunk_size)
    
    def __enter__(self):
        assert self.stream is None, "This audio source is already inside a context manager"
        self.audio = p_audio.PyAudio()
        
        try:
            device_info = self.audio.get_device_info_by_index(self.device_index) if self.device_index is not None else self.audio.get_default_input_device_info()
            self.SAMPLE_RATE = self.SAMPLE_RATE or int(device_info["defaultSampleRate"])
            self.CHUNK = self.CHUNK or 1024
            
            self.stream = self.audio.open(
                input_device_index=self.device_index, channels=1,
                format=p_audio.paInt16, rate=self.SAMPLE_RATE, frames_per_buffer=self.CHUNK,
                input=True, as_loopback=True # CRITICAL FLAG
            )
        except Exception:
            self.audio.terminate()
            raise
            
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            self.stream.close()
        finally:
            self.stream = None
            self.audio.terminate()

class AssistantOverlay(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Assistant Overlay")
        self.geometry("600x250+100+100") # Compact UI
        self.attributes('-topmost', True) # Always on top
        
        # Solid dark grey overlay with 85% opacity (instead of total transparency)
        self.configure(bg='#1c1c1c')
        self.wm_attributes('-alpha', 0.85) 
        
        # Remove standard window decorations (title bar, borders)
        self.overrideredirect(True)
        
        self.is_listening = False
        self.last_speech_time = time.time()
        self.accumulated_text = ""
        self.message_queue = queue.Queue()
        
        # Text display area with custom colored tags
        self.text_display = tk.Text(self, font=('Consolas', 13, 'bold'), bg='#1c1c1c', fg='#ffffff', 
                                    wrap=tk.WORD, borderwidth=0, highlightthickness=0, padx=10, pady=10)
        self.text_display.pack(expand=True, fill='both')
        
        # Configure text color tags
        self.text_display.tag_config("system", foreground="#888888") # Light Grey
        self.text_display.tag_config("user", foreground="#00ffff")   # Cyan
        self.text_display.tag_config("ai", foreground="#ffff00")     # Bright Yellow (Highly Readable)
        
        self.add_text("Stealth Mode Ready. F7 toggles Mic. F8 captures Screen.", tag="system")

        # Allow moving the window by clicking & dragging anywhere on it
        self.text_display.bind("<ButtonPress-1>", self.start_move)
        self.text_display.bind("<B1-Motion>", self.do_move)
        
        # Wait a moment for the window handle to initialize before setting API flags
        self.after(500, self.setup_stealth_mechanisms)
        
        self.update_display()
        
        # Start the background listening thread
        self.listen_thread = threading.Thread(target=self.transcribe_and_assist, daemon=True)
        self.listen_thread.start()
        
        # Setup hotkey for screen capturing (Coding questions) & toggle listen
        self.setup_hotkeys()

    def start_move(self, event):
        self.x = event.x
        self.y = event.y

    def do_move(self, event):
        deltax = event.x - self.x
        deltay = event.y - self.y
        x = self.winfo_x() + deltax
        y = self.winfo_y() + deltay
        self.geometry(f"+{x}+{y}")

    def setup_hotkeys(self):
        # Press F8 to trigger a screen capture and solve a coding question
        try:
            keyboard.add_hotkey('f8', self.trigger_solve_screen)
            keyboard.add_hotkey('f7', self.toggle_listen)
            self.add_text("[HOTKEYS] F7: Mic | F8: Capture", tag="system")
        except Exception as e:
            self.add_text(f"[SYSTEM] Failed to register hotkeys: {e}", tag="system")

    def toggle_listen(self):
        self.is_listening = not self.is_listening
        
        if self.is_listening:
            self.text_display.configure(fg="cyan")
            self.add_text("[SYSTEM] RECORDING ON: Listening continuously...", tag="system")
            self.accumulated_text = ""
            self.last_speech_time = time.time()
        else:
            self.text_display.configure(fg="#ffffff")
            self.add_text("[SYSTEM] RECORDING OFF", tag="system")

    def auto_trigger_llm(self, text_to_process):
        """Fires off the LLM without blocking or dropping the rest of the conversation."""
        threading.Thread(target=self.call_openrouter, args=(text_to_process,), daemon=True).start()

    def trigger_solve_screen(self):
        self.add_text("[SYSTEM] Capturing screen...", tag="system")
        threading.Thread(target=self.solve_screen_task, daemon=True).start()

    def solve_screen_task(self):
        try:
            # Capture the entire screen
            screenshot = ImageGrab.grab()
            
            # Convert screen image to base64 JPEG format for OpenRouter
            buffered = BytesIO()
            screenshot.save(buffered, format="JPEG", quality=50) 
            img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
            
            self.add_text("[Generating Answer from Screen...]", tag="system")
            
            # For vision, few free models exist. Fallback logic:
            models_to_try = [
                "google/gemma-4-31b-it:free",
                "google/gemma-4-26b-a4b-it:free",
                "openai/gpt-4o-mini" # Low-cost but reliable vision fallback
            ]
            
            for model_id in models_to_try:
                try:
                    response = client.chat.completions.create(
                        model=model_id, 
                        messages=[
                            {
                                "role": "system",
                                "content": "You are a senior developer helping a candidate in an interview. Output direct solution code. Follow code with 2 ultra-short bullet points explaining logic. Max 40 words outside of code. Do NOT hallucinate."
                            },
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": "Solve the coding question visible on my screen."},
                                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_str}"}}
                                ]
                            }
                        ],
                        stream=True
                    )
                    
                    self.add_text(f"[AI Screen Solution]:\n", tag="system", end="")
                    
                    for chunk in response:
                        if chunk.choices[0].delta.content is not None:
                            text_chunk = chunk.choices[0].delta.content
                            self.add_text(text_chunk, tag="ai", end="")
                            
                    self.add_text("\n-------------", tag="system")
                    return # Sucess
                except Exception as e:
                    if "429" in str(e):
                        continue # Try next model
                    else:
                        self.add_text(f"[ERROR (Screen)]: {str(e)}\n")
                        return
                    
            self.add_text(f"[ERROR]: {str(e)}", tag="system")
        except Exception as e:
            self.add_text(f"[ERROR (Screen Setup)]: {str(e)}", tag="system")

    def setup_stealth_mechanisms(self):
        hwnd = self.winfo_id()
        
        # 1. Try to make window click-through so it doesn't interrupt standard mouse usage
        try:
            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x00080000
            WS_EX_TRANSPARENT = 0x00000020
            
            # Note: click-through can sometimes cause input issues, keeping it commented or simple
            # You can experiment with adding WS_EX_TRANSPARENT if you want it to ignore mouse clicks completely
        except Exception as e:
            pass
            
        # 2. Hide from screen capture (Zoom, Teams, Meet, Slack, Discord)
        try:
            # Requires Windows 10 version 2004 (Build 19041) or later
            user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        except Exception as e:
            self.message_queue.put(("[ERROR]: Failed stealth overlay.", "system", "\n"))

    def update_display(self):
        try:
            while True:
                msg, tag, end = self.message_queue.get_nowait()
                if tag:
                    self.text_display.insert(tk.END, msg + end, tag)
                else:
                    self.text_display.insert(tk.END, msg + end)
                self.text_display.see(tk.END)
                # Auto-clear disabled so standard window stays visible. Will manually clear if needed.
        except queue.Empty:
            pass
        self.after(50, self.update_display) # Quicker UI updates

    def add_text(self, text, tag=None, end="\n"):
        self.message_queue.put((text, tag, end))
        print(text) # Also print to console for debugging

    def call_openrouter(self, user_question):
        self.add_text("[Generating Answer...]", tag="system")
        
        # Free models can face upstream rate limits. We use a fallback list.
        models_to_try = [
            "google/gemma-4-31b-it:free",
            "google/gemma-4-26b-a4b-it:free",
            "meta-llama/llama-3-8b-instruct:free",
            "mistralai/mistral-7b-instruct:free",
            "openrouter/auto" # Fallback if everything else is rate limited
        ]
        
        for model_id in models_to_try:
            try:
                response = client.chat.completions.create(
                    model=model_id,
                    messages=[
                        {"role": "system", "content": "You are a stealth interview assistant. Give ULTRA-SHORT, direct answers. MAXIMUM 2 bullet points. Be extremely concise. Use sentence fragments. Do not explain, just give the core answer. Under 20 words maximum."},
                        {"role": "user", "content": f"Answer this question instantly: {user_question}"}
                    ],
                    stream=True # TURN ON STREAMING FOR INSTANT SPEED
                )
                
                # Streaming Output
                self.add_text(f"[AI]: ", tag="system", end="")
                
                for chunk in response:
                    if chunk.choices[0].delta.content is not None:
                        text_chunk = chunk.choices[0].delta.content
                        self.add_text(text_chunk, tag="ai", end="")
                
                self.add_text("\n-------------", tag="system")
                return # Stop after a successful request
            except Exception as e:
                # If it's a rate limit (429), just silently move to the next iteration
                if "429" in str(e):
                    continue 
                else:
                    self.add_text(f"[ERROR]: {str(e)}", tag="system")
                    return # Stop on other critical errors
        
        # If it loops through all models and fails
        self.add_text(f"[ERROR]: All free models are currently rate-limited by OpenRouter.", tag="system")

    def transcribe_and_assist(self):
        recognizer = sr.Recognizer()
        
        # We default to standard microphone. To capture interviewer audio (loopback), 
        # the user must enable "Stereo Mix" in Windows Sound Settings and set as Default Device.
        microphone_source = sr.Microphone()

        while True:
            try:
                with microphone_source as source:
                    self.add_text("[SYSTEM] Adjusting audio levels...", tag="system")
                    recognizer.adjust_for_ambient_noise(source, duration=1)
                    self.add_text(f"[SYSTEM] Ready. Select 'Stereo Mix' in Windows as default Mic to hear interviewer.", tag="system")
                    
                    while True:
                        # Sleep immediately if not active
                        if not self.is_listening:
                            time.sleep(0.5)
                            self.accumulated_text = ""
                            continue

                        # Auto-trigger if paused for more than 2 seconds, then reset.
                        if self.accumulated_text and (time.time() - self.last_speech_time) > 2.0:
                            text_to_process = self.accumulated_text.strip()
                            if len(text_to_process) > 6:
                                # Spikes off the LLM process while keeping the mic listening continuously
                                self.add_text(f"[SYSTEM] Pause detected -> Generating", tag="system")
                                self.auto_trigger_llm(text_to_process)
                            self.accumulated_text = ""

                        try:
                            # Smaller slice timeout means it processes the stream faster
                            audio = recognizer.listen(source, timeout=1, phrase_time_limit=3)
                            text = recognizer.recognize_google(audio).strip()
                            
                            if self.is_listening and text:
                                self.accumulated_text += " " + text
                                self.last_speech_time = time.time()
                                
                                # Just visually dump the streaming transcript
                                self.add_text(f"[Transcript]: {self.accumulated_text.strip()}", tag="user")

                        except sr.UnknownValueError:
                            pass
                        except sr.WaitTimeoutError:
                            pass
            except Exception as outer_e:
                self.add_text(f"[SYSTEM] Audio Reconnecting: {outer_e}", tag="system")
                time.sleep(1)

if __name__ == "__main__":
    app = AssistantOverlay()
    app.mainloop()
