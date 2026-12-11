import os
from enum import IntEnum

from gi.repository import GLib


class Level(IntEnum):
    NONE = 0
    BEGINNER = 1
    INTERMEDIATE = 2
    ADVANCED = 3


class Exercise:
    def __init__(self, id: str, title: str, text: str, level: Level):
        self.id = id
        self.title = title
        self.text = text
        self.level = level


def texts_dir() -> str:
    return os.path.join(GLib.get_user_data_dir(), "rytmograf", "texts")


def _parse_name(file_id: str):
    if file_id.startswith("1_"):
        return file_id[2:], Level.BEGINNER
    if file_id.startswith("2_"):
        return file_id[2:], Level.INTERMEDIATE
    if file_id.startswith("3_"):
        return file_id[2:], Level.ADVANCED
    return file_id, Level.NONE


def scan() -> list[Exercise]:
    result: list[Exercise] = []
    directory = texts_dir()

    try:
        entries = os.listdir(directory)
    except OSError as e:
        print(f"Не удалось открыть каталог {directory}: {e}")
        return result

    for name in entries:
        if not name.endswith(".txt"):
            continue
        full_path = os.path.join(directory, name)
        if not os.path.isfile(full_path):
            continue

        try:
            with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                contents = f.read()
        except OSError as e:
            print(f"Пропущен {name}: {e}")
            continue

        contents = contents.replace("\r\n", "\n").replace("\r", "\n")
        contents = " ".join(line.strip() for line in contents.split("\n") if line.strip())
        if not contents:
            continue

        file_id = name[:-4]
        title, level = _parse_name(file_id)
        result.append(Exercise(file_id, title, contents, level))

    result.sort(key=lambda ex: (int(ex.level), ex.title.lower()))
    return result
