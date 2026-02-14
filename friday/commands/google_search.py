# friday/commands/google_search.py
from .base import BaseCommand


class GoogleSearchCommand(BaseCommand):
    """
    Smart Google search:
      - 'google python decorators'
      - 'search on google machine learning'
      - 'open google and search pandas'
    """
    priority = 20

    def matches(self, text: str) -> bool:
        text = text.lower()
        return "google" in text or "search on google" in text

    def execute(self, agent, text: str) -> bool:
        agent.open_google_from_query(text)
        return True
