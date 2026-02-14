# friday/commands/dynamic_apps_cmd.py
from __future__ import annotations

from .base import BaseCommand
import os
import json
import subprocess
import platform

from friday.app_scanner import scan_start_menu_for_apps


class DynamicAppLauncherCommand(BaseCommand):
    """
    Generic app launcher.

    Examples:
      - 'open chrome'
      - 'start whatsapp'
      - 'open word'
      - 'start paint'

    It uses apps_map.json (project root) to map spoken app name -> exe path.
    If apps_map.json does not exist, it auto-scans the Start Menu and creates it.
    """
    priority = 45  # after AppsCommand, before Gemini / filesystem

    def __init__(self):
        """
        Loads apps_map.json if available.
        Otherwise auto-scans Start Menu and generates it.
        """
        self.app_map: dict[str, str] = {}

        try:
            # determine project root → .../friday/commands -> .../friday -> project root
            here = os.path.dirname(os.path.abspath(__file__))
            root = os.path.abspath(os.path.join(here, "..", ".."))
            path = os.path.join(root, "apps_map.json")

            if os.path.exists(path):
                # load existing mapping
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                self.app_map = {k.lower(): v for k, v in raw.items()}
                print(f"[DynamicAppLauncher] Loaded {len(self.app_map)} apps from apps_map.json")

            else:
                # auto-generate from Start Menu shortcuts
                print("[DynamicAppLauncher] apps_map.json not found → scanning installed apps...")
                apps = scan_start_menu_for_apps()
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(apps, f, indent=4)

                self.app_map = {k.lower(): v for k, v in apps.items()}
                print(f"[DynamicAppLauncher] Generated apps_map.json with {len(self.app_map)} entries")

        except Exception as e:
            print("[DynamicAppLauncher] Error loading or generating apps_map:", e)
            self.app_map = {}

    # --------------------------------------------------------
    # Command matching
    # --------------------------------------------------------
    def matches(self, text: str) -> bool:
        """
        Trigger on 'open X' / 'start X' but avoid conflicts
        with VS Code/Spotify (handled by AppsCommand) and
        file/folder operations.
        """
        low = text.lower().strip()

        if not (low.startswith("open ") or low.startswith("start ")):
            return False

        # ignore known special cases handled elsewhere
        if "vs code" in low or "spotify" in low:
            return False

        # Avoid confusion with file system
        if "folder" in low or "file" in low:
            return False

        # Extract potential app key
        app_key = self._extract_app_key(low)
        if not app_key:
            return False

        # If we have it in map, yes we handle it
        if app_key in self.app_map:
            return True

        # Optional: still return True so we can try generic launch
        return True

    # --------------------------------------------------------
    # Command execution
    # --------------------------------------------------------
    def execute(self, agent, text: str) -> bool:
        low = text.lower().strip()
        app_key = self._extract_app_key(low)
        if not app_key:
            agent._tts("I did not catch which app to open.")
            return True

        # Try mapped path first
        exe = self.app_map.get(app_key)

        if exe:
            agent._tts(f"Opening {app_key}, sir.")
            try:
                self._launch_executable(exe)
                agent.last_opened_app = app_key
            except Exception as e:
                agent._tts(f"I couldn't open {app_key}. {e}")
            return True

        # Fallback: try to run the app name directly
        agent._tts(f"I don't know {app_key} yet. Trying to open it directly.")
        try:
            self._launch_executable(app_key)
            agent.last_opened_app = app_key
        except Exception as e:
            agent._tts(
                f"Sorry, I could not open {app_key}. "
                f"Please add it to apps_map dot json with its full path."
            )
            print("[DynamicAppLauncher] Launch error:", e)
        return True

    # --------------------------------------------------------
    # Helper methods
    # --------------------------------------------------------
    def _extract_app_key(self, low: str) -> str | None:
        """
        From 'open whatsapp' -> 'whatsapp'
             'start google chrome' -> 'google chrome'
        """
        if low.startswith("open "):
            app_part = low[len("open "):]
        elif low.startswith("start "):
            app_part = low[len("start "):]
        else:
            return None

        # Clean up extra words like 'app', 'application'
        for junk in (" app", " application"):
            if app_part.endswith(junk):
                app_part = app_part[: -len(junk)]

        app_part = app_part.strip()
        return app_part or None

    def _launch_executable(self, exe: str):
        """
        Launch an app. exe can be full path (C:\\...) or just 'notepad.exe'.
        """
        sys_name = platform.system()

        if sys_name == "Windows":
            # If full path, use os.startfile; else let 'start' handle it
            if os.path.isabs(exe) and os.path.exists(exe):
                os.startfile(exe)
            else:
                # Use the 'start' command so Windows resolves it (PATH / app alias)
                subprocess.Popen(["cmd", "/c", "start", "", exe], shell=True)
        else:
            # Basic fallback for non-Windows (not really used in your case)
            subprocess.Popen([exe])
