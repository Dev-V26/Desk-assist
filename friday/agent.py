# friday/agent.py
import os
import re
import time
import datetime
import urllib.parse
import threading
import subprocess
import platform
import webbrowser

import numpy as np
import speech_recognition as sr
import win32com.client
import google.generativeai as genai
import pyautogui

from friday.commands import get_all_commands

# Gemini model name (works with latest API)
_GEMINI_MODEL_NAME = "gemini-1.5-flash-latest"

# Dictation hotwords
DICTATION_START_HOTWORDS = {
    "friday start writing",
    "start dictation",
    "start writing",
    "take notes",
}
DICTATION_STOP_HOTWORDS = {
    "friday stop writing",
    "stop dictation",
    "stop writing",
    "finish notes",
    "end dictation",
}


class VoiceAgent:
    """
    Friday voice agent.
    Uses a command/skill system for clean extensibility.
    Runs in a background thread and talks to the UI via callbacks.
    """

    def __init__(self, gemini_api_key: str):
        # --- callbacks (set by UI) ---
        self.on_listening      = lambda: None
        self.on_speaking       = lambda: None
        self.on_idle           = lambda: None
        self.on_status         = lambda msg: None
        self.on_error          = lambda msg: None
        self.on_go_home        = lambda: None
        self.on_user_partial   = lambda text: None
        self.on_user_final     = lambda text: None
        self.on_audio_level    = lambda level: None  # 0.0..1.0

        # --- state ---
        self.stop_event = threading.Event()
        self._thread = None
        self.mode = "HOME"  # HOME | CHAT | DICTATE
        self._go_home_requested = False
        self.last_opened_app = None  # "browser", "vscode", "spotify", etc.

        # --- TTS engine ---
        self.speaker = win32com.client.Dispatch("SAPI.SpVoice")

        # --- logs ---
        self.CHAT_LOG_DIR = "Chat Logs"
        os.makedirs(self.CHAT_LOG_DIR, exist_ok=True)
        self._session_start = datetime.datetime.now()
        self._log_filename = os.path.join(
            self.CHAT_LOG_DIR,
            f"Friday_{self._session_start.strftime('%Y%m%d_%H%M%S')}.txt"
        )
        self._log_header()

        # --- Gemini ---
        genai.configure(api_key=gemini_api_key)
        self._gemini_model = genai.GenerativeModel(_GEMINI_MODEL_NAME)

        # --- commands/skills registry ---
        self.commands = get_all_commands()

        # --- startup ---
        self._tts("Hello greeting, I am A I agent and my name is Friday")
        self.on_status("Ready.")

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _log_header(self):
        header = [
            "================ CHAT SESSION =================",
            f"Session start: {self._session_start.strftime('%A, %d %B %Y %I:%M:%S %p')}",
            "Agent: Friday AI",
            "================================================",
            ""
        ]
        with open(self._log_filename, "a", encoding="utf-8") as f:
            f.write("\n".join(header) + "\n")

    def _log_line(self, role: str, text: str):
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(self._log_filename, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {role}: {text}\n")

    # ------------------------------------------------------------------
    # TTS
    # ------------------------------------------------------------------
    def _tts(self, text: str):
        try:
            self.on_speaking()
            self.speaker.Speak(text)
        except Exception:
            pass
        finally:
            self.on_idle()

    # ------------------------------------------------------------------
    # Small utilities
    # ------------------------------------------------------------------
    @staticmethod
    def _sanitize_filename(name: str) -> str:
        if not name:
            return "NewItem"
        invalid = '<>:"/\\|?*'
        for ch in invalid:
            name = name.replace(ch, "")
        name = name.strip().strip(".")
        return name or "NewItem"

    @staticmethod
    def _ensure_unique_path(path: str) -> str:
        base, ext = os.path.splitext(path)
        i = 1
        candidate = path
        while os.path.exists(candidate):
            candidate = f"{base} ({i}){ext}"
            i += 1
        return candidate

    @staticmethod
    def _expand_path(p: str) -> str:
        return os.path.normpath(os.path.expandvars(os.path.expanduser(p)))

    @staticmethod
    def _resolve_folder_by_name_only(spoken: str) -> str:
        home = os.path.expanduser("~")
        s = (spoken or "").strip().lower()
        if s in {"desktop"}:
            return os.path.join(home, "Desktop")
        if s in {"documents", "document", "docs"}:
            return os.path.join(home, "Documents")
        if s in {"downloads", "download"}:
            return os.path.join(home, "Downloads")
        if not s:
            s = "NewFolder"
        safe = VoiceAgent._sanitize_filename(s)
        return os.path.join(home, "Documents", safe)

    # ------------------------------------------------------------------
    # Window control (for "go back")
    # ------------------------------------------------------------------
    def _minimize_all_windows(self):
        """Minimize all windows (Win + D on Windows)."""
        try:
            if platform.system() == "Windows":
                pyautogui.hotkey("win", "d")
        except Exception as e:
            self.on_error(f"Minimize error: {e}")

    def handle_go_back(self):
        """
        Called when user says 'go back'.

        - Minimize all windows (Chrome, VS Code, etc.)
        - Tell the UI to restore & focus Friday window (via on_go_home callback)
        """
        self._tts("Going back.")
        self._minimize_all_windows()
        self.last_opened_app = None
        self.mode = "HOME"
        self.on_go_home()
        self.on_status("Back to Home.")

    # ------------------------------------------------------------------
    # Speech-to-text (long capture)
    # ------------------------------------------------------------------
    def takecommand_long(
        self,
        device_index=None,
        max_total_seconds=90,
        segment_timeout=4,
        segment_phrase_limit=20,
        end_silence_window=2,
        end_keyword="over",
    ) -> str:
        """
        Captures a full user utterance composed of segments.
        Sends partial text + mic level updates to UI.
        """
        r = sr.Recognizer()
        collected = []
        start_time = time.time()
        last_segment_time = start_time

        try:
            with sr.Microphone(device_index=device_index) as source:
                self._meter = _LevelMeter(self.on_audio_level, device_index=device_index)
                self._meter.start()
                self.on_listening()
                r.adjust_for_ambient_noise(source, duration=0.6)
                self.on_status("(Speak now. Say 'over' to finish.)")

                while not self.stop_event.is_set():
                    if time.time() - start_time > max_total_seconds:
                        break

                    try:
                        audio = r.listen(
                            source,
                            timeout=segment_timeout,
                            phrase_time_limit=segment_phrase_limit,
                        )
                    except sr.WaitTimeoutError:
                        if time.time() - last_segment_time >= end_silence_window:
                            break
                        else:
                            continue

                    segment_text = ""
                    try:
                        segment_text = r.recognize_google(audio, language="en-in")
                    except sr.UnknownValueError:
                        continue
                    except sr.RequestError as e:
                        self.on_error(f"Speech API error: {e}")
                        continue

                    if segment_text:
                        self.on_status(f"User (segment): {segment_text}")
                        self.on_user_partial(segment_text)
                        collected.append(segment_text)
                        last_segment_time = time.time()

                        low = segment_text.lower()

                        # In dictation: stop on dictation stop hotwords
                        if self.mode == "DICTATE" and any(
                            h in low for h in DICTATION_STOP_HOTWORDS
                        ):
                            break

                        # Global "go back"
                        if "go back" in low:
                            self._go_home_requested = True
                            break

                        # Optional 'over' keyword
                        if end_keyword and end_keyword.lower() in low.split():
                            cleaned = segment_text.rsplit(end_keyword, 1)[0].strip()
                            if cleaned:
                                collected[-1] = cleaned
                            break

        except OSError as e:
            self.on_error(f"Microphone error: {e}")
            try:
                typed = input("Keyboard fallback (type your message): ").strip()
                return typed.lower()
            except Exception:
                return ""

        finally:
            try:
                self._meter.stop()
            except Exception:
                pass
            self.on_idle()
            final_text = " ".join(collected).strip().lower()
            if final_text:
                self.on_user_final(final_text)
            return final_text

    # ------------------------------------------------------------------
    # Web helpers (Google / YouTube)
    # ------------------------------------------------------------------
    def open_youtube_from_query(self, query: str):
        q = query.lower().strip()
        m = re.search(r"youtube\s+search\s+(.*)", q)
        if m:
            term = m.group(1).strip()
        else:
            m = re.search(r"search\s+(?:on\s+)?youtube(?:\s+for)?\s+(.*)", q)
            if m:
                term = m.group(1).strip()
            else:
                m = re.search(r"(?:open|start|launch)\s+youtube(?:\s+(.*))?$", q)
                term = (m.group(1).strip() if m and m.group(1) else "")
                term = re.sub(r"^(?:and\s+)?(?:search\s+)?(?:for\s+)?", "", term).strip()

        if term:
            url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(term)
            self._tts(f"Searching YouTube for {term}.")
        else:
            url = "https://www.youtube.com/"
            self._tts("Opening YouTube.")
        webbrowser.open_new_tab(url)
        self.last_opened_app = "browser"

    def open_google_from_query(self, query: str):
        q = query.lower().strip()
        term = ""
        m = re.search(r"google\s+search\s+(.*)", q)
        if m:
            term = m.group(1).strip()
        else:
            m = re.search(r"search\s+(?:on\s+)?google(?:\s+for)?\s+(.*)", q)
            if m:
                term = m.group(1).strip()
            else:
                m = re.search(r"(?:open|start|launch)\s+google(?:\s+(.*))?$", q)
                if m:
                    term = (m.group(1) or "").strip()
                    term = re.sub(r"^(?:and\s+)?(?:search\s+)?(?:for\s+)?", "", term).strip()
                else:
                    m = re.search(r"^google\s+(.*)$", q)
                    if m:
                        term = m.group(1).strip()

        if term:
            url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(term)
            self._tts(f"Searching Google for {term}.")
        else:
            url = "https://www.google.com/"
            self._tts("Opening Google.")
        webbrowser.open_new_tab(url)
        self.last_opened_app = "browser"

    # ------------------------------------------------------------------
    # Gemini
    # ------------------------------------------------------------------
    def gemini_one_off(self, prompt: str):
        header = f"Gemini response for Prompt: {prompt}\n" + "*" * 36 + "\n\n"
        try:
            resp = self._gemini_model.generate_content(prompt)
            text = header + (getattr(resp, "text", "") or "")
        except Exception as e:
            text = header + f"[ERROR] {e}"

        os.makedirs("Gemini", exist_ok=True)
        filename = f"Gemini/{prompt[13:300]}.txt"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(text)
        self._tts("Saved Gemini response.")
        return filename

    def chat(self, query: str) -> str:
        if not query:
            return ""
        self._log_line("User", query)
        system_hint = (
            "You are Friday AI, a helpful desktop voice assistant. "
            "Answer briefly, clearly, and helpfully. Use plain English."
        )
        prompt = f"{system_hint}\n\nUser: {query}\nFriday:"
        try:
            resp = self._gemini_model.generate_content(prompt)
            text = (getattr(resp, "text", "") or "").strip()
            if not text:
                text = "I'm here, but I couldn't generate a response just now."
        except Exception as e:
            text = f"Gemini error: {e}. Please check your GEMINI_API_KEY and quota."
        self._log_line("Friday", text)
        self._tts(text)
        return text

    # ------------------------------------------------------------------
    # File-system + dictation helpers
    # ------------------------------------------------------------------
    def _ask(self, prompt_tts: str, stop_word: str = None) -> str:
        self._tts(prompt_tts)
        self.on_listening()
        ans = self.takecommand_long()
        if not ans:
            return ""
        if stop_word and stop_word in ans:
            return ""
        return ans.strip()

    def _confirm_yes_no(self, question_tts: str) -> bool:
        ans = self._ask(question_tts + " Say yes or no.")
        return ans.lower() in {"yes", "yeah", "yup", "ya", "sure", "ok", "okay"}

    def _resolve_quick_location(self, spoken: str) -> str:
        if not spoken:
            return os.path.expanduser("~")
        s = spoken.strip()
        s_lower = s.lower().replace("\\", "/")
        if ":" in s_lower or s_lower.startswith("/") or "\\" in s:
            return self._expand_path(s)
        home = os.path.expanduser("~")
        if "desktop" in s_lower:
            return os.path.join(home, "Desktop")
        if "documents" in s_lower or "document" in s_lower or "docs" in s_lower:
            return os.path.join(home, "Documents")
        if "downloads" in s_lower or "download" in s_lower:
            return os.path.join(home, "Downloads")
        return os.path.join(home, s.strip())

    def _append_line(self, path: str, line: str):
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(line.rstrip() + "\n")
        except Exception as e:
            self.on_error(f"Write error: {e}")

    def create_folder_interactive(self):
        loc_spoken = self._ask(
            "Please tell me the location where I should create the folder. "
            "You can say Desktop, Documents, Downloads, or a full path like D drive Projects."
        )
        if not loc_spoken:
            self._tts("I did not get the location.")
            return
        folder_parent = self._resolve_quick_location(loc_spoken)
        raw_name = self._ask("What should be the folder name?")
        if not raw_name:
            self._tts("I did not get the folder name.")
            return
        name = self._sanitize_filename(raw_name)
        target = self._expand_path(os.path.join(folder_parent, name))
        target_unique = self._ensure_unique_path(target)
        try:
            os.makedirs(target_unique, exist_ok=True)
            msg = f"Folder created at {target_unique}."
            self._log_line("Friday", msg)
            self._tts("Folder created successfully.")
        except Exception as e:
            err = f"Failed to create folder. {e}"
            self._log_line("Friday", err)
            self._tts("Sorry, I could not create the folder.")

    def create_file_interactive(self):
        loc_spoken = self._ask(
            "In which folder should I create the file? "
            "You can say Desktop, Documents, Downloads, or just the folder name."
        )
        if not loc_spoken:
            self._tts("I did not get the folder name.")
            return
        folder_parent = self._resolve_folder_by_name_only(loc_spoken)
        raw_name = self._ask(
            "What should be the file name? You can include extension like report dot text."
        )
        if not raw_name:
            self._tts("I did not get the file name.")
            return

        spoken = (
            raw_name.lower()
            .replace(" dot ", ".")
            .replace(" dot", ".")
            .replace("dot ", ".")
        )
        name = self._sanitize_filename(spoken)
        base, ext = os.path.splitext(name)
        if not ext:
            if self._confirm_yes_no("Do you want me to make it a text file?"):
                ext = ".txt"
            name = base + ext

        target = self._expand_path(os.path.join(folder_parent, name))
        target_unique = self._ensure_unique_path(target)

        try:
            os.makedirs(os.path.dirname(target_unique), exist_ok=True)
            with open(target_unique, "w", encoding="utf-8") as f:
                if target_unique.lower().endswith(".txt"):
                    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    f.write(f"Created by Friday AI on {now}\n")
            msg = f"File created at {target_unique}."
            self._log_line("Friday", msg)
            self._tts("File created successfully.")
        except Exception as e:
            err = f"Failed to create file. {e}"
            self._log_line("Friday", err)
            self._tts("Sorry, I could not create the file.")

    def _run_dictation_loop(self, target_path: str):
        self.mode = "DICTATE"
        self._tts(
            f"Dictation started. I am writing to {os.path.basename(target_path)}. "
            f"Say 'Friday stop writing' to finish."
        )
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._append_line(target_path, f"--- Dictation started {now} ---")

        while not self.stop_event.is_set():
            self.on_status("Dictation: listening…")
            text = self.takecommand_long(
                max_total_seconds=120,
                segment_timeout=6,
                segment_phrase_limit=25,
                end_silence_window=3,
                end_keyword=None,
            )
            if self.stop_event.is_set():
                break
            if self._go_home_requested:
                self._go_home_requested = False
                self._tts("Exiting dictation. Back to Home.")
                break
            if not text:
                self._tts("No speech detected. Stopping dictation.")
                break

            low = text.lower().strip()

            if any(h in low for h in DICTATION_STOP_HOTWORDS):
                self._tts("Dictation finished.")
                break

            if "go back" in low:
                self._tts("Exiting dictation. Back to Home.")
                break

            self._append_line(target_path, text)
            self._log_line("Dictation", text)

        now2 = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._append_line(target_path, f"--- Dictation ended {now2} ---")
        self.mode = "HOME"
        self.on_go_home()

    def _start_dictation_interactive(self):
        loc_spoken = self._ask(
            "Where should I save your notes? "
            "Say Desktop, Documents, Downloads or just a folder name."
        )
        if not loc_spoken:
            self._tts("I did not get the location.")
            return
        folder_parent = self._resolve_folder_by_name_only(loc_spoken)

        raw_name = self._ask(
            "What should be the file name? You can say, for example, meeting notes dot text."
        )
        if not raw_name:
            self._tts("I did not get the file name.")
            return

        spoken = (
            raw_name.lower()
            .replace(" dot ", ".")
            .replace(" dot", ".")
            .replace("dot ", ".")
        )
        name = self._sanitize_filename(spoken)
        base, ext = os.path.splitext(name)
        if not ext:
            if self._confirm_yes_no("Do you want me to make it a text file?"):
                ext = ".txt"
            name = base + ext

        target = self._expand_path(os.path.join(folder_parent, name))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        target = self._ensure_unique_path(target)

        try:
            with open(target, "w", encoding="utf-8") as f:
                now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                f.write(f"Created by Friday AI on {now}\n")
        except Exception as e:
            self._tts(f"Sorry, I couldn't create the file. {e}")
            return

        self._run_dictation_loop(target)

    # ------------------------------------------------------------------
    # Chat mode loop
    # ------------------------------------------------------------------
    def _run_chat_mode(self):
        self._tts(
            "Starting chat with Friday AI, say 'exit chat' or 'go back' to stop."
        )
        self.mode = "CHAT"
        while not self.stop_event.is_set():
            self.on_status("Friday is Listening...")
            q2 = self.takecommand_long()
            if self.stop_event.is_set():
                break
            if not q2:
                continue
            low2 = q2.lower()
            if any(kw in low2 for kw in ("exit chat", "stop chat", "go back")):
                self._tts("Ending chat with Friday AI.")
                self.mode = "HOME"
                self.on_go_home()
                break
            self.chat(q2)

    # ------------------------------------------------------------------
    # Main voice loop
    # ------------------------------------------------------------------
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self.stop_event.clear()
        self._go_home_requested = False
        self.mode = "HOME"
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self.on_status("Agent started.")

    def stop(self):
        self.stop_event.set()
        self.on_status("Stopping agent...")

    def _run_loop(self):
        while not self.stop_event.is_set():
            self.on_status("Listening...")
            query = self.takecommand_long()
            if self.stop_event.is_set():
                break

            if self._go_home_requested:
                self._go_home_requested = False
                self.handle_go_back()
                continue

            if not query:
                continue

            self._tts(query)
            low = query.lower()

            # global "go back"
            if "go back" in low:
                self.handle_go_back()
                continue

            # Dictation start
            if any(h in low for h in DICTATION_START_HOTWORDS):
                self._start_dictation_interactive()
                continue

            # Chat mode
            if "start chat with friday" in low or "friday chat" in low:
                self._run_chat_mode()
                continue

            # --- Skill / Command dispatch ---
            handled = False
            for cmd in self.commands:
                if cmd.matches(low):
                    handled = cmd.execute(self, query)
                    break

            if handled:
                continue

            # fallback
            self._tts(
                "Sorry, I didn't understand. Say 'start chat with Friday' to chat."
            )


# ---- Mic level meter (PyAudio) ----
try:
    import pyaudio
    _HAVE_PYAUDIO = True
except Exception:
    _HAVE_PYAUDIO = False


class _LevelMeter:
    def __init__(self, on_level, device_index=None, rate=16000, chunk=1024):
        self.on_level = on_level
        self.device_index = device_index
        self.rate = rate
        self.chunk = chunk
        self._thr = None
        self._stop = threading.Event()

    def start(self):
        if not _HAVE_PYAUDIO or (self._thr and self._thr.is_alive()):
            return
        self._stop.clear()
        self._thr = threading.Thread(target=self._run, daemon=True)
        self._thr.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        if not _HAVE_PYAUDIO:
            return
        pa = pyaudio.PyAudio()
        try:
            stream = pa.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=self.rate,
                input=True,
                frames_per_buffer=self.chunk,
                input_device_index=self.device_index,
            )
        except Exception:
            pa.terminate()
            return
        try:
            smooth = 0.0
            while not self._stop.is_set():
                try:
                    data = stream.read(self.chunk, exception_on_overflow=False)
                except Exception:
                    continue
                pcm = np.frombuffer(data, dtype=np.int16).astype(np.float32)
                if pcm.size == 0:
                    continue
                rms = float(np.sqrt(np.mean(np.square(pcm))) / 32768.0)
                level = min(1.0, rms * 4.0)
                smooth = smooth * 0.85 + level * 0.15
                try:
                    self.on_level(smooth)
                except Exception:
                    pass
        finally:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                pass
            pa.terminate()
