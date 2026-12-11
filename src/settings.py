import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio


class Settings:
    SCHEMA_ID = "org.rytmograf"

    def __init__(self):
        self._settings = Gio.Settings.new(self.SCHEMA_ID)

    @property
    def font_size(self) -> int:
        return self._settings.get_int("font-size")

    @font_size.setter
    def font_size(self, value: int):
        self._settings.set_int("font-size", value)

    @property
    def case_sensitive(self) -> bool:
        return self._settings.get_boolean("case-sensitive")

    @case_sensitive.setter
    def case_sensitive(self, value: bool):
        self._settings.set_boolean("case-sensitive", value)

    @property
    def last_exercise(self) -> str:
        return self._settings.get_string("last-exercise")

    @last_exercise.setter
    def last_exercise(self, value: str):
        self._settings.set_string("last-exercise", value)

    @property
    def window_width(self) -> int:
        return self._settings.get_int("window-width")

    @window_width.setter
    def window_width(self, value: int):
        self._settings.set_int("window-width", value)

    @property
    def window_height(self) -> int:
        return self._settings.get_int("window-height")

    @window_height.setter
    def window_height(self, value: int):
        self._settings.set_int("window-height", value)

    @property
    def window_maximized(self) -> bool:
        return self._settings.get_boolean("window-maximized")

    @window_maximized.setter
    def window_maximized(self, value: bool):
        self._settings.set_boolean("window-maximized", value)
