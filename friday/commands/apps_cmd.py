# friday/commands/apps_cmd.py
from .base import BaseCommand
import os
import platform
import subprocess


class AppsCommand(BaseCommand):
    """
    Opens desktop apps:
      - 'open vs code'
      - 'start vs code'
      - 'open spotify'
      - 'play music in spotify'
    """
    priority = 40

    def matches(self, text: str) -> bool:
        low = text.lower()
        return (
            "open vs code" in low
            or "start vs code" in low
            or "open spotify" in low
            or "play music in spotify" in low
        )

    def execute(self, agent, text: str) -> bool:
        low = text.lower()
        sys_name = platform.system()

        # VS Code
        if "open vs code" in low or "start vs code" in low:
            agent._tts("Opening VS Code, sir.")
            try:
                if sys_name == "Windows":
                    code_path = r"C:\Users\Admin\AppData\Local\Programs\Microsoft VS Code\Code.exe"
                    if os.path.exists(code_path):
                        os.startfile(code_path)
                    else:
                        subprocess.Popen(["code"])
                else:
                    subprocess.Popen(["code"])
                agent.last_opened_app = "vscode"
            except Exception as e:
                agent._tts(f"I couldn't open VS Code. {e}")
            return True

        # Spotify
        if "open spotify" in low or "play music in spotify" in low:
            agent._tts("Opening Spotify, sir.")
            try:
                if sys_name == "Windows":
                    spotify_path = r"C:\Users\Admin\AppData\Local\Microsoft\WindowsApps\Spotify.exe"
                    if os.path.exists(spotify_path):
                        os.startfile(spotify_path)
                    else:
                        subprocess.Popen(["spotify"])
                else:
                    subprocess.Popen(["spotify"])
                agent.last_opened_app = "spotify"
            except Exception as e:
                agent._tts(f"I couldn't open Spotify. {e}")
            return True

        return False
