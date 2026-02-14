# friday/commands/time_cmd.py
from .base import BaseCommand
import datetime


class TimeCommand(BaseCommand):
    """
    Answers time/date questions:
      - 'what is time'
      - 'what time is it'
      - 'time kya hua'
    """
    priority = 30

    PHRASES = (
        "what is time",
        "what's the time",
        "what time is it",
        "time kya hua",
        "time",
    )

    def matches(self, text: str) -> bool:
        low = text.lower()
        return any(p in low for p in self.PHRASES)

    def execute(self, agent, text: str) -> bool:
        now = datetime.datetime.now()
        time_str = now.strftime("%I:%M %p")
        date_str = now.strftime("%A, %d %B %Y")
        agent._tts(f"Today is {date_str}. The time is {time_str}.")
        return True
