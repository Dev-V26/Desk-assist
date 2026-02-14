# friday/commands/gemini_cmd.py
from .base import BaseCommand


class GeminiDumpCommand(BaseCommand):
    """
    Uses Gemini to generate a response and saves it as a text file:
      - 'using gemini, explain ...'
    """
    priority = 50

    def matches(self, text: str) -> bool:
        return "using gemini" in text.lower()

    def execute(self, agent, text: str) -> bool:
        agent._tts("Using Gemini AI, sir.")
        agent.gemini_one_off(text)
        return True
