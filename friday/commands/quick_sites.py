# friday/commands/quick_sites.py
from .base import BaseCommand


class QuickSitesCommand(BaseCommand):
    """
    Handles things like:
      - 'open github'
      - 'open chatgpt'
      - 'open wikipedia'
    """
    priority = 10  # check this before generic google search

    SITES = {
        "github": "https://www.github.com",
        "chatgpt": "https://www.chatgpt.com",
        "wikipedia": "https://www.wikipedia.org",
        "google": "https://www.google.com",
        "sis": "https://app.utu.ac.in/EngineeringSIS/Login.aspx",
        "student login": "https://app.utu.ac.in/stud/",
    }

    def matches(self, text: str) -> bool:
        text = text.lower()
        if not text.startswith("open "):
            return False
        for name in self.SITES:
            if f"open {name}" in text:
                return True
        return False

    def execute(self, agent, text: str) -> bool:
        low = text.lower()
        for name, url in self.SITES.items():
            if f"open {name}" in low:
                agent._tts(f"Opening {name} sir...")
                import webbrowser
                webbrowser.open_new_tab(url)
                agent.last_opened_app = "browser"
                return True
        return False
