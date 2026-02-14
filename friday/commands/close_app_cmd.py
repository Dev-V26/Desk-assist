# friday/commands/close_app_cmd.py
from __future__ import annotations

from .base import BaseCommand
import os
import json
import psutil


class CloseAppCommand(BaseCommand):
    """
    Handles:
      - 'close chrome'
      - 'close whatsapp'
      - 'close discord'
      - 'exit spotify'

    It tries to:
      1) Load apps_map.json (to know exe names)
      2) Kill processes whose name matches that app
    """
    priority = 46  # after DynamicAppLauncherCommand

    def __init__(self):
        self.app_map: dict[str, str] = {}

        try:
            here = os.path.dirname(os.path.abspath(__file__))
            root = os.path.abspath(os.path.join(here, "..", ".."))
            path = os.path.join(root, "apps_map.json")

            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                self.app_map = {k.lower(): v for k, v in raw.items()}
                print(f"[CloseApp] Loaded {len(self.app_map)} apps from apps_map.json")
            else:
                print("[CloseApp] apps_map.json not found; will rely on process names only.")
        except Exception as e:
            print("[CloseApp] Error loading apps_map.json:", e)
            self.app_map = {}

    # --------------------------------------------------------
    # Matching
    # --------------------------------------------------------
    def matches(self, text: str) -> bool:
        low = text.lower().strip()

        if low.startswith("close ") or low.startswith("exit "):
            return True

        # You can add more phrases if you want:
        # if "shut down" in low and not "system" in low: ...
        return False

    # --------------------------------------------------------
    # Execution
    # --------------------------------------------------------
    def execute(self, agent, text: str) -> bool:
        low = text.lower().strip()

        app_key = self._extract_app_key(low)
        if not app_key:
            agent._tts("I did not catch which app to close.")
            return True

        # Try to get exe name from apps_map.json
        exe_name = None
        exe_path = self.app_map.get(app_key)

        if exe_path:
            exe_name = os.path.basename(exe_path).lower()  # chrome.exe
        else:
            # fallback guess: '<app_key>.exe'
            exe_name = f"{app_key}.exe"

        killed = self._kill_processes(exe_name, app_key)

        if killed:
            agent._tts(f"Closed {app_key}.")
        else:
            agent._tts(f"I could not find any running process for {app_key}.")

        return True

    # --------------------------------------------------------
    # Helpers
    # --------------------------------------------------------
    def _extract_app_key(self, low: str) -> str | None:
        """
        'close chrome'   -> 'chrome'
        'exit discord'   -> 'discord'
        """
        if low.startswith("close "):
            app_part = low[len("close "):]
        elif low.startswith("exit "):
            app_part = low[len("exit "):]
        else:
            return None

        # strip extra words like 'app'
        for junk in (" app", " application"):
            if app_part.endswith(junk):
                app_part = app_part[: -len(junk)]

        app_part = app_part.strip()
        return app_part or None

    def _kill_processes(self, exe_name: str, app_key: str) -> bool:
        """
        Kill any process whose name matches exe_name (case-insensitive).
        Returns True if at least one process was killed.
        """
        exe_name = exe_name.lower()
        killed_any = False

        for proc in psutil.process_iter(["name"]):
            try:
                name = proc.info.get("name")
                if not name:
                    continue
                name_low = name.lower()

                # Match either full exe name or startswith app key
                if name_low == exe_name or name_low.startswith(app_key):
                    proc.kill()
                    killed_any = True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        return killed_any
