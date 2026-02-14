# friday/commands/youtube_search.py
from .base import BaseCommand


class YouTubeSearchCommand(BaseCommand):
    """
    YouTube search:
      - 'open youtube'
      - 'youtube search lo-fi beats'
      - 'search on youtube for python tutorial'
    """
    priority = 25

    def matches(self, text: str) -> bool:
        return "youtube" in text.lower()

    def execute(self, agent, text: str) -> bool:
        agent.open_youtube_from_query(text)
        return True
