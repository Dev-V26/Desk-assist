# friday/commands/__init__.py
from .base import BaseCommand
from .quick_sites import QuickSitesCommand
from .google_search import GoogleSearchCommand
from .youtube_search import YouTubeSearchCommand
from .time_cmd import TimeCommand
from .apps_cmd import AppsCommand
from .gemini_cmd import GeminiDumpCommand
from .filesystem_cmd import FileSystemCommand
from .dynamic_apps_cmd import DynamicAppLauncherCommand
from .close_app_cmd import CloseAppCommand          # NEW
from .switch_app_cmd import SwitchAppCommand        # NEW


def get_all_commands() -> list[BaseCommand]:
    """
    Return all command objects, sorted by priority (low number first).
    """
    commands: list[BaseCommand] = [
        QuickSitesCommand(),
        GoogleSearchCommand(),
        YouTubeSearchCommand(),
        TimeCommand(),
        AppsCommand(),
        DynamicAppLauncherCommand(),
        CloseAppCommand(),      # NEW
        SwitchAppCommand(),     # NEW
        GeminiDumpCommand(),
        FileSystemCommand(),
    ]
    commands.sort(key=lambda c: c.priority)
    return commands
