# friday/commands/switch_app_cmd.py
from __future__ import annotations

from .base import BaseCommand
import os
import json
import pygetwindow as gw


class SwitchAppCommand(BaseCommand):
    """
    Handles:
      - 'switch to chrome'
      - 'switch to vs code'
      - 'switch to whatsapp'
      - 'bring chrome to front'

    It uses window titles + optional mapping from apps_map.json.
    """
    priority = 47  # after CloseAppCommand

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
                print(f"[SwitchApp] Loaded {len(self.app_map)} apps from apps_map.json")
            else:
                print("[SwitchApp] apps_map.json not found; will rely only on window titles.")
        except Exception as e:
            print("[SwitchApp] Error loading apps_map.json:", e)
            self.app_map = {}

    # --------------------------------------------------------
    # Matching
    # --------------------------------------------------------
    def matches(self, text: str) -> bool:
        low = text.lower().strip()
        return (
            low.startswith("switch to ")
            or low.startswith("focus ")
            or low.startswith("bring ")
        )

    # --------------------------------------------------------
    # Execution
    # --------------------------------------------------------
    def execute(self, agent, text: str) -> bool:
        low = text.lower().strip()
        app_key = self._extract_app_key(low)
        if not app_key:
            agent._tts("I did not catch which app to switch to.")
            return True

        if self._focus_window_for_app(app_key):
            agent._tts(f"Switching to {app_key}.")
        else:
            agent._tts(f"I could not find any window for {app_key}.")
        return True

    # --------------------------------------------------------
    # Helpers
    # --------------------------------------------------------
    def _extract_app_key(self, low: str) -> str | None:
        """
        'switch to chrome'         -> 'chrome'
        'focus visual studio code' -> 'visual studio code'
        'bring whatsapp to front'  -> 'whatsapp'
        """
        app_part = None

        if low.startswith("switch to "):
            app_part = low[len("switch to "):]
        elif low.startswith("focus "):
            app_part = low[len("focus "):]
        elif low.startswith("bring "):
            app_part = low[len("bring "):]
            # optionally strip phrase 'to front'
            if app_part.endswith(" to front"):
                app_part = app_part[: -len(" to front")]

        if not app_part:
            return None

        for junk in (" app", " application"):
            if app_part.endswith(junk):
                app_part = app_part[: -len(junk)]

        app_part = app_part.strip()
        return app_part or None

    def _focus_window_for_app(self, app_key: str) -> bool:
        """
        Try to find a window whose title contains app_key.
        If found, restore + activate it.
        """
        app_key = app_key.lower()
        windows = gw.getAllTitles()

        # First pass: exact substring match
        for title in windows:
            if not title:
                continue
            if app_key in title.lower():
                return self._activate_window_by_title(title)

        # Second pass: loose match using known app names from apps_map.json
        for name in self.app_map.keys():
            if app_key in name or name in app_key:
                for title in windows:
                    if not title:
                        continue
                    if name in title.lower():
                        return self._activate_window_by_title(title)

        return False

    def _activate_window_by_title(self, title: str) -> bool:
        try:
            wins = gw.getWindowsWithTitle(title)
            if not wins:
                return False
            win = wins[0]
            try:
                win.restore()
            except Exception:
                pass
            win.activate()
            return True
        except Exception as e:
            print("[SwitchApp] Error activating window:", e)
            return False
