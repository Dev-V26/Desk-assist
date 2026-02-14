# friday/commands/base.py
from __future__ import annotations
from abc import ABC, abstractmethod


class BaseCommand(ABC):
    """
    Base class for all Friday commands.
    Each command decides:
      - when it should trigger (matches)
      - what to do (execute)
    """
    # lower priority = checked earlier
    priority: int = 100

    @abstractmethod
    def matches(self, text: str) -> bool:
        """Return True if this command should handle the given text."""
        raise NotImplementedError

    @abstractmethod
    def execute(self, agent, text: str) -> bool:
        """
        Perform the action.
        Return True if handled, False otherwise.
        """
        raise NotImplementedError
