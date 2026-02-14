# friday/commands/filesystem_cmd.py
from .base import BaseCommand


class FileSystemCommand(BaseCommand):
    """
    Handles:
      - 'create folder ...'
      - 'make folder ...'
      - 'create file ...'
      - 'make file ...'
    """
    priority = 60

    def matches(self, text: str) -> bool:
        low = text.lower()
        return (
            "create folder" in low
            or "make folder" in low
            or "create file" in low
            or "make file" in low
        )

    def execute(self, agent, text: str) -> bool:
        low = text.lower()
        if "create folder" in low or "make folder" in low:
            agent.create_folder_interactive()
            return True
        if "create file" in low or "make file" in low:
            agent.create_file_interactive()
            return True
        return False
