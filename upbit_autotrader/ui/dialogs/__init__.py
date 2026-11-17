"""Dialogs subpackage (SOLID SRP split: one dialog per module)."""
from .emergency import EmergencyCloseDialog
from .help import HelpDialog
from .preset import PresetManagerDialog
from .settings import SettingsDialog
from .styles import DARK_STYLESHEET

__all__ = ["DARK_STYLESHEET","PresetManagerDialog","HelpDialog","SettingsDialog","EmergencyCloseDialog"]
