from enum import Enum


class CharState(Enum):
    PENDING = 0
    CORRECT = 1
    ERROR = 2
    CORRECTED = 3


class TypingEngine:
    def __init__(self):
        self.text = ""
        self.position = 0
        self.total_errors = 0
        self.is_active = False
        self.states = []
        self.last_char_event = None

    def load(self, new_text: str):
        self.text = new_text
        self.position = 0
        self.total_errors = 0
        self.is_active = False
        self.states = [CharState.PENDING] * len(new_text)

    def start(self):
        if not self.text:
            return
        self.position = 0
        self.total_errors = 0
        self.states = [CharState.PENDING] * len(self.text)
        self.is_active = True

    def reset(self):
        self.position = 0
        self.total_errors = 0
        self.is_active = False
        self.states = [CharState.PENDING] * len(self.text)

    def process_char(self, pressed: str, case_sensitive: bool) -> bool:
        """Возвращает True, если тренировка завершена этим символом."""
        if not self.is_active or self.position >= len(self.text):
            return False

        expected = self._normalize(self.text[self.position], case_sensitive)
        actual = self._normalize(pressed, case_sensitive)

        if actual == expected:
            if self.states[self.position] == CharState.ERROR:
                self.states[self.position] = CharState.CORRECTED
            else:
                self.states[self.position] = CharState.CORRECT
            self.position += 1
            self.last_char_event = (expected, True)
            if self.position >= len(self.text):
                self.is_active = False
                return True
            return False
        else:
            self.states[self.position] = CharState.ERROR
            self.total_errors += 1
            self.last_char_event = (expected, False)
            return False

    def get_state(self, index: int) -> CharState:
        if 0 <= index < len(self.states):
            return self.states[index]
        return CharState.PENDING

    @staticmethod
    def _normalize(ch: str, case_sensitive: bool) -> str:
        if ch == "ё":
            return "е"
        if ch == "Ё":
            return "Е"
        if case_sensitive:
            return ch
        return ch.lower()
