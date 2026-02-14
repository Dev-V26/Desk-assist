# hotword.py
import time
import sys
import subprocess
import speech_recognition as sr

# Hotwords
TRIGGER_START = "friday start"
TRIGGER_STOP  = "friday stop"

LANG = "en-in"
DEBOUNCE_SECONDS = 4  # avoid double-triggering too fast

ui_proc = None
_last_trigger_ts = 0.0


def is_ui_running():
    """Check if Friday UI (app.py) is already running."""
    return ui_proc is not None and ui_proc.poll() is None


def launch_ui():
    """Start Friday UI (app.py) if not already running."""
    global ui_proc, _last_trigger_ts
    if is_ui_running():
        print("UI already running; ignoring start trigger.")
        return
    print("✅ Hotword detected. Launching Friday UI…")
    ui_proc = subprocess.Popen([sys.executable, "app.py"])
    _last_trigger_ts = time.time()


def stop_ui():
    """Stop Friday UI if running (but keep hotword listener alive)."""
    global ui_proc, _last_trigger_ts
    if not is_ui_running():
        print("No Friday UI running; ignoring stop trigger.")
        return

    print("🛑 Hotword detected. Stopping Friday UI…")
    try:
        ui_proc.terminate()
        try:
            ui_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            ui_proc.kill()
    except Exception as e:
        print("Error stopping UI:", e)
    finally:
        ui_proc = None
        _last_trigger_ts = time.time()


def hotword_callback(recognizer: sr.Recognizer, audio: sr.AudioData):
    """Called automatically whenever the mic hears a short phrase."""
    global _last_trigger_ts
    try:
        text = recognizer.recognize_google(audio, language=LANG).lower().strip()
        if not text:
            return

        print("Heard:", text)

        now = time.time()
        # debounce to avoid multiple triggers on one phrase
        if now - _last_trigger_ts < DEBOUNCE_SECONDS:
            return

        if TRIGGER_START in text:
            launch_ui()
        elif TRIGGER_STOP in text:
            stop_ui()

    except sr.UnknownValueError:
        # couldn't understand audio – ignore silently
        pass
    except Exception as e:
        print("Recognizer error:", e)


def main():
    r = sr.Recognizer()
    mic = sr.Microphone()

    # brief calibration
    with mic as source:
        print("Calibrating for ambient noise…")
        r.adjust_for_ambient_noise(source, duration=0.6)

    print("🎧 Friday Hotword is listening for:")
    print("   -", repr(TRIGGER_START))
    print("   -", repr(TRIGGER_STOP))

    # background listener – non-blocking
    stop_bg = r.listen_in_background(mic, hotword_callback, phrase_time_limit=3)

    try:
        while True:
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\nStopping hotword listener…")
    finally:
        try:
            stop_bg(wait_for_stop=False)
        except Exception:
            pass

        # clean up UI if still running
        if is_ui_running():
            try:
                ui_proc.terminate()
            except Exception:
                pass


if __name__ == "__main__":
    main()
