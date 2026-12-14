# Rytmograf

Тренажёр набора текста для GTK4 с историей тренировок и графиком прогресса.

## Возможности

- Посимвольная подсветка в стиле Monkeytype: непройденный текст тусклый, пройденный светлый, ошибка — красный, исправлено — жёлтый, текущий символ подчёркнут.
- Live-метрики: CPM (симв./мин), WPM (слов/мин), точность (%), время, ошибки, время за сегодня. CPM выделен бирюзовым, WPM — голубым, точность — светло-бирюзовым, ошибки — красным.
- Индикатор прогресса (полоса под метриками).
- Мини-график скорости в реальном времени под текстом.
- Случайный выбор текста из каталога; смена текста по завершении, кнопкой «Сбросить» или «Другой текст».
- Уровни сложности по префиксу имени файла.
- Учёт регистра (опционально).
- Размер шрифта A− / A+ (14–36 px), сохраняется.
- История в SQLite (скорость, точность, дата).
- График прогресса: скорость и точность, периоды день / 10 дней / месяц (все записи) / всё время (среднее по неделям), tooltip.
- Бейдж «Новый рекорд» при превышении общего лучшего результата по всем текстам.
- Кастомный CSS.
- Автосохранение геометрии окна и настроек.
- Тёмная тема по умолчанию.

## Требования

Linux, Python 3.10+, GTK 4, PyGObject, pycairo.

**Arch Linux:**

```bash
sudo pacman -S python python-gobject python-cairo gtk4
```

## Запуск

```bash
git clone https://github.com/ВАШ_ЛОГИН/rytmograf.git
cd rytmograf
python3 main.py
```

## Как добавить тексты

Тексты — обычные `.txt` файлы в UTF-8. Каталог:

```
~/.local/share/rytmograf/texts/
```

Создаётся автоматически при первом запуске. Формат имени файла:

| Префикс | Уровень | Пример |
|---|---|---|
| `1_` | Начальный | `1_morning.txt` |
| `2_` | Средний | `2_city.txt` |
| `3_` | Продвинутый | `3_technology.txt` |
| без префикса | Без уровня | `custom.txt` |

Префикс отрезается от названия. Содержимое: многострочные файлы **склеиваются в одну строку** через пробел (чтобы не набирать Enter). Пустые и битые файлы пропускаются.

## Где хранятся данные

| Что | Где |
|---|---|
| Тексты | `~/.local/share/rytmograf/texts/*.txt` |
| История | `~/.local/share/rytmograf/history.db` |
| Настройки | GSettings, схема `org.rytmograf` |

### Установка схемы GSettings

```bash
sudo cp data/org.rytmograf.gschema.xml /usr/share/glib-2.0/schemas/
sudo glib-compile-schemas /usr/share/glib-2.0/schemas/
```

Без `sudo`:

```bash
mkdir -p build/schemas
cp data/org.rytmograf.gschema.xml build/schemas/
glib-compile-schemas build/schemas/
GSETTINGS_SCHEMA_DIR=build/schemas python3 main.py
```

## Структура

```
rytmograf/
├── main.py
├── run.sh
├── data/
│   ├── org.rytmograf.gschema.xml
│   └── style.css
└── src/
    ├── application.py
    ├── window.py
    ├── typing_engine.py
    ├── text_loader.py
    ├── history_db.py
    ├── settings.py
    ├── history_dialog.py
    └── chart_dialog.py
```

## Ограничения

- Раскладка не переключается автоматически.
- Нет импорта/удаления текстов через UI.
- Подкаталоги не сканируются.

## Лицензия

MIT License
