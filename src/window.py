import math
import os
import random
import sys
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

from .chart_dialog import ChartDialog
from .history_db import HistoryDB
from .key_stats import KeyStats
from .history_dialog import HistoryDialog
from .settings import Settings
from .text_loader import scan, texts_dir
from .typing_engine import CharState, TypingEngine


MIN_FONT_SIZE = 14
MAX_FONT_SIZE = 36
FONT_STEP = 2


class RytmografWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title("Rytmograf")
        self.set_default_size(900, 640)
        self.set_size_request(600, 480)

        self._ensure_texts_dir()

        self.settings = Settings()
        self.history = HistoryDB()
        self.key_stats = KeyStats()
        self.engine = TypingEngine()
        self.exercises = scan()
        self.current_exercise = None
        self.used_exercises = set()

        self.training_start_time = None
        self.training_duration = 0.0
        self.timer_id = None
        self._last_keycode = None
        self._last_key_time = 0.0
        self._current_run_is_record = False
        self.speed_history = []
        self._last_keypress_time = None
        self._done_fade_timer = None
        self._confetti_particles = []
        self._confetti_timer = None
        self._mini_hover_x = None

        self._build_ui()
        self._apply_settings()
        self._install_key_controller()
        self._load_random_exercise()
        self._update_live_metrics()
        self._update_today_duration()
        self._update_days_count()

        self.connect("close-request", self._on_close_request)

        if self.settings.window_maximized:
            self.maximize()

    def _handle_hotkey(self, keyval, keycode, state):
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if not ctrl:
            return False
        # Не реагируем, если зажат Alt или Super (чтобы не перехватывать чужие комбинации)
        if state & (Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK):
            return False

        letter = self._keycode_to_letter(keycode)
        if letter is None:
            return False

        if letter == "n":
            self._on_change_clicked(None)
            return True
        if letter == "r":
            self._on_reset_clicked(None)
            return True
        if letter == "h":
            self._on_history_clicked(None)
            return True
        if letter == "g":
            self._on_chart_clicked(None)
            return True
        if letter == "k":
            self._on_key_stats_clicked(None)
            return True
        if letter == "o":
            self._on_load_clicked(None)
            return True
        return False

    def _keycode_to_letter(self, keycode):
        mapping = {
            57: "n",
            27: "r",
            43: "h",
            42: "g",
            45: "k",
            32: "o",
        }
        return mapping.get(keycode)

    # ---------- Каталог ----------

    def _ensure_texts_dir(self):
        directory = texts_dir()
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError as e:
            print(f"Не удалось создать каталог текстов {directory}: {e}", file=sys.stderr)

    # ---------- Настройки ----------

    def _apply_settings(self):
        width = self.settings.window_width
        height = self.settings.window_height
        if width > 0 and height > 0:
            self.set_default_size(width, height)
        self.case_checkbox.set_active(self.settings.case_sensitive)
        self.case_checkbox.connect("toggled", self._on_case_toggled)
        self._apply_font_size()

    def _on_case_toggled(self, checkbox):
        self.settings.case_sensitive = checkbox.get_active()

    def _apply_font_size(self):
        size = self.settings.font_size
        if hasattr(self, "tag_font"):
            self.text_buffer.remove_tag(self.tag_font,
                                        self.text_buffer.get_start_iter(),
                                        self.text_buffer.get_end_iter())
        else:
            self.tag_font = self.text_buffer.create_tag("font-size")
        self.tag_font.set_property("size-points", size)
        self.text_buffer.apply_tag(self.tag_font,
                                   self.text_buffer.get_start_iter(),
                                   self.text_buffer.get_end_iter())
        self.font_size_label.set_text(f"{size} px")
        self.decrease_font_button.set_sensitive(size > MIN_FONT_SIZE)
        self.increase_font_button.set_sensitive(size < MAX_FONT_SIZE)

    def _on_decrease_font(self, _button):
        new_size = max(MIN_FONT_SIZE, self.settings.font_size - FONT_STEP)
        if new_size != self.settings.font_size:
            self.settings.font_size = new_size
            self._apply_font_size()

    def _on_increase_font(self, _button):
        new_size = min(MAX_FONT_SIZE, self.settings.font_size + FONT_STEP)
        if new_size != self.settings.font_size:
            self.settings.font_size = new_size
            self._apply_font_size()

    def _on_close_request(self, _window):
        self.settings.window_maximized = self.is_maximized()
        if not self.is_maximized():
            width = self.get_width()
            height = self.get_height()
            if width > 0 and height > 0:
                self.settings.window_width = width
                self.settings.window_height = height
        self.history.backup()
        self.history.close()
        self.key_stats.close()
        return False

    # ---------- UI ----------

    def _build_ui(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(0)
        box.set_margin_bottom(16)
        box.set_margin_start(16)
        box.set_margin_end(16)

        header = Gtk.Label(label="Rytmograf")
        header.add_css_class("title-2")
        header.set_halign(Gtk.Align.CENTER)
        header.set_margin_top(8)
        box.append(header)

        options_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

#        logo_path = os.path.join(
#            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
#            "assets",
#            "rytmograf.png",
#        )
#        header = Gtk.Image.new_from_file(logo_path)
#        header.set_pixel_size(64)
#        header.set_valign(Gtk.Align.CENTER)
#        options_row.append(header)

        self.case_checkbox = Gtk.CheckButton(label="Учитывать регистр")
        options_row.append(self.case_checkbox)

        font_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.decrease_font_button = Gtk.Button(label="A−")
        self.decrease_font_button.add_css_class("font-button")
        self.decrease_font_button.connect("clicked", self._on_decrease_font)
        self.increase_font_button = Gtk.Button(label="A+")
        self.increase_font_button.add_css_class("font-button")
        self.increase_font_button.connect("clicked", self._on_increase_font)
        self.font_size_label = Gtk.Label(label="22 px")
        self.font_size_label.add_css_class("font-size-value")
        font_box.append(self.decrease_font_button)
        font_box.append(self.font_size_label)
        font_box.append(self.increase_font_button)
        options_row.append(font_box)

        self.done_label = Gtk.Label(label="Закончено")
        self.done_label.add_css_class("done-label")
        self.done_label.set_visible(False)
        options_row.append(self.done_label)

        box.append(options_row)

        live_panel = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)
        live_panel.add_css_class("live-panel")
        self.speed_label = self._make_metric(live_panel, "CPM", "metric-cpm")
        self.wpm_label = self._make_metric(live_panel, "WPM", "metric-wpm")
        self.accuracy_label = self._make_metric(live_panel, "Точность", "metric-accuracy")
        self.time_label = self._make_metric(live_panel, "Время")
        self.errors_label = self._make_metric(live_panel, "Ошибки", "metric-errors")
        self.today_label = self._make_metric(live_panel, "Сессия")

        self.days_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.days_box.set_hexpand(True)
        self.days_box.set_halign(Gtk.Align.END)
        days_caption = Gtk.Label(label="Дней")
        days_caption.add_css_class("dim-label")
        days_caption.set_halign(Gtk.Align.END)
        self.days_label = Gtk.Label(label="—")
        self.days_label.add_css_class("title-4")
        self.days_label.add_css_class("metric-days")
        self.days_label.set_halign(Gtk.Align.END)
        self.days_box.append(days_caption)
        self.days_box.append(self.days_label)
        live_panel.append(self.days_box)

        self.record_badge = Gtk.Label(label="★ Новый рекорд")
        self.record_badge.add_css_class("record-badge")
        self.record_badge.set_visible(False)
        self.record_badge.set_valign(Gtk.Align.CENTER)
        live_panel.append(self.record_badge)

        box.append(live_panel)

        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_show_text(False)
        box.append(self.progress_bar)

        self.text_view = Gtk.TextView()
        self.text_view.set_editable(False)
        self.text_view.set_cursor_visible(False)
        self.text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.text_view.set_monospace(True)
        self.text_buffer = self.text_view.get_buffer()

        self.tag_correct = self.text_buffer.create_tag("correct", foreground="#d1d0c5")
        self.tag_error = self.text_buffer.create_tag("error", foreground="#e47777")
        self.tag_corrected = self.text_buffer.create_tag("corrected", foreground="#e0be69")
        self.tag_current = self.text_buffer.create_tag(
            "current", underline=Pango.Underline.SINGLE
        )

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(False)
        scrolled.set_size_request(-1, 340)
        scrolled.set_child(self.text_view)
        box.append(scrolled)

        self.speed_chart = Gtk.DrawingArea()
        self.speed_chart.set_content_height(120)
        self.speed_chart.set_hexpand(True)
        self.speed_chart.set_draw_func(self._draw_speed_chart)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_speed_chart_motion)
        motion.connect("leave", self._on_speed_chart_leave)
        self.speed_chart.add_controller(motion)
        box.append(self.speed_chart)

        buttons_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.continue_button = self._make_icon_button(
            "continue.svg", "Продолжить (новый текст)", self._on_continue_clicked
        )
        self.reset_button = self._make_icon_button(
            "reset.svg", "Сбросить текущий текст", self._on_reset_clicked
        )
        self.change_button = self._make_icon_button(
            "change.svg", "Сменить текст", self._on_change_clicked
        )
        self.history_button = self._make_icon_button(
            "history.svg", "История тренировок", self._on_history_clicked
        )
        self.chart_button = self._make_icon_button(
            "chart.svg", "График прогресса", self._on_chart_clicked
        )
        self.key_stats_button = self._make_icon_button(
            "keyboard.svg", "Тяжёлые клавиши", self._on_key_stats_clicked
        )
        buttons_row.append(self.continue_button)
        buttons_row.append(self.reset_button)
        buttons_row.append(self.change_button)
        buttons_row.append(self.history_button)
        buttons_row.append(self.chart_button)
        buttons_row.append(self.key_stats_button)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        buttons_row.append(spacer)

        self.load_button = self._make_icon_button(
            "file-plus.svg", "Загрузить текст", self._on_load_clicked
        )
        buttons_row.append(self.load_button)

        box.append(buttons_row)

        self.overlay = Gtk.Overlay()
        self.overlay.set_child(box)

        self.confetti_area = Gtk.DrawingArea()
        self.confetti_area.set_hexpand(True)
        self.confetti_area.set_vexpand(True)
        self.confetti_area.set_draw_func(self._draw_confetti)
        self.confetti_area.set_can_target(False)
        self.overlay.add_overlay(self.confetti_area)

        self.set_child(self.overlay)

    def _make_metric(self, parent, label_text: str, value_class: str = None) -> Gtk.Label:
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        caption = Gtk.Label(label=label_text)
        caption.add_css_class("dim-label")
        caption.set_halign(Gtk.Align.START)
        value = Gtk.Label(label="—")
        value.add_css_class("title-4")
        if value_class:
            value.add_css_class(value_class)
        value.set_halign(Gtk.Align.START)
        col.append(caption)
        col.append(value)
        parent.append(col)
        return value

    def _make_icon_button(self, icon_name: str, tooltip: str, callback) -> Gtk.Button:
        button = Gtk.Button()
        button.add_css_class("flat-icon-button")
        button.set_tooltip_text(tooltip)
        button.set_size_request(36, 36)

        icons_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data",
            "icons",
        )
        icon_path = os.path.join(icons_dir, icon_name)

        image = Gtk.Image.new_from_file(icon_path)
        image.set_pixel_size(20)
        button.set_child(image)
        button.connect("clicked", callback)
        return button

    # ---------- Тексты ----------

    def _load_random_exercise(self) -> bool:
        if not self.exercises:
            self.current_exercise = None
            self.engine.load("")
            self.text_buffer.set_text("Положите .txt файлы в " + texts_dir())
            self._update_live_metrics()
            return False

        available = [ex for ex in self.exercises if ex.id not in self.used_exercises]
        if not available:
            self.used_exercises.clear()
            available = list(self.exercises)

        self.current_exercise = random.choice(available)
        self.used_exercises.add(self.current_exercise.id)
        self.engine.load(self.current_exercise.text)
        self.engine.start()
        self.text_buffer.set_text("")
        self.text_buffer.set_text(self.engine.text)
        self._render_text()
        self._update_live_metrics()
        self.continue_button.set_sensitive(False)
        self.continue_button.remove_css_class("suggested-action")
        self._hide_done_label()
        self.text_view.grab_focus()
        return True

    # ---------- Обработка клавиш ----------

    def _install_key_controller(self):
        controller = Gtk.EventControllerKey()
        controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        controller.connect("key-pressed", self._on_key_pressed)
        self.add_controller(controller)

    def _on_key_pressed(self, _controller, keyval, keycode, state):
        # Горячие клавиши (проверяем до всего остального)
        if self._handle_hotkey(keyval, keycode, state):
            return True

        if not self.engine.is_active:
            return False

        if state & (Gdk.ModifierType.CONTROL_MASK
                    | Gdk.ModifierType.ALT_MASK
                    | Gdk.ModifierType.SUPER_MASK):
            return False

        self._last_keypress_time = time.monotonic()

        now = time.monotonic()
        if keycode == self._last_keycode and (now - self._last_key_time) < 0.03:
            self._last_key_time = now
            return True
        self._last_keycode = keycode
        self._last_key_time = now

        if keyval in (0xFF08, 0xFFFF):  # BackSpace, Delete
            return True

        if keyval == 0xFF0D:  # Return
            ch = "\n"
        else:
            unicode_val = Gdk.keyval_to_unicode(keyval)
            if unicode_val == 0:
                return False
            ch = chr(unicode_val)

        if self.training_start_time is None:
            self.training_start_time = time.monotonic()
            self._start_live_timer()

        finished = self.engine.process_char(ch, self.case_checkbox.get_active())
        event = self.engine.last_char_event
        if event is not None:
            symbol, ok = event
            if ok:
                self.key_stats.record_correct(symbol)
            else:
                self.key_stats.record_error(symbol)

        if finished:
            self._finish_training()
        else:
            self._render_text()
            self._update_live_metrics()

        return True

    # ---------- Тренировка ----------

    def _on_continue_clicked(self, _button):
        if self.engine.is_active:
            return
        self._stop_live_timer()
        self.training_start_time = None
        self.training_duration = 0.0
        self._current_run_is_record = False
        self.speed_history = []
        self._last_keypress_time = None
        self.speed_chart.queue_draw()
        self._hide_record_badge()
        self._load_random_exercise()

    def _on_reset_clicked(self, _button):
        self._stop_live_timer()
        self.training_start_time = None
        self.training_duration = 0.0
        self._current_run_is_record = False
        self.speed_history = []
        self._last_keypress_time = None
        self.speed_chart.queue_draw()
        self._hide_record_badge()

        if self.current_exercise is not None:
            self.engine.load(self.current_exercise.text)
            self.engine.start()
            self.text_buffer.set_text("")
            self.text_buffer.set_text(self.engine.text)
            self._render_text()
            self._update_live_metrics()
            self.continue_button.set_sensitive(False)
            self.continue_button.remove_css_class("suggested-action")
            self._hide_done_label()
            self.text_view.grab_focus()

    def _on_change_clicked(self, _button):
        self._stop_live_timer()
        self.training_start_time = None
        self.training_duration = 0.0
        self._current_run_is_record = False
        self.speed_history = []
        self._last_keypress_time = None
        self.speed_chart.queue_draw()
        self._hide_record_badge()
        self._load_random_exercise()
    
    def _on_load_clicked(self, _button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Загрузить текст")
        txt_filter = Gtk.FileFilter()
        txt_filter.set_name("TXT files")
        txt_filter.add_suffix("txt")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(txt_filter)
        dialog.set_filters(filters)
        dialog.open(self, None, self._on_file_chosen)

    def _on_file_chosen(self, dialog, result):
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return
        if file is None:
            return

        path = file.get_path()
        if path is None:
            self._show_error("Не удалось получить путь к файлу.")
            return

        if not path.lower().endswith(".txt"):
            self._show_error("Файл должен быть .txt")
            return

        try:
            size = os.path.getsize(path)
        except OSError as e:
            self._show_error(f"Не удалось прочитать файл: {e}")
            return

        if size > 1024 * 1024:
            self._show_error("Файл больше 1 МБ.")
            return

        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                contents = f.read()
        except OSError as e:
            self._show_error(f"Не удалось прочитать файл: {e}")
            return

        contents = contents.replace("\r\n", "\n").replace("\r", "\n")
        contents = " ".join(line.strip() for line in contents.split("\n") if line.strip())
        if not contents:
            self._show_error("Файл пустой.")
            return

        self._load_custom_text(contents, os.path.basename(path))

    def _load_custom_text(self, text: str, title: str):

        from .text_loader import Exercise, Level

        self._stop_live_timer()
        self.training_start_time = None
        self.training_duration = 0.0
        self._current_run_is_record = False
        self.speed_history = []
        self._last_keypress_time = None
        self.speed_chart.queue_draw()
        self._hide_record_badge()
        self._hide_done_label()

        self.current_exercise = Exercise(
            id=f"custom-{int(time.time())}",
            title=title,
            text=text,
            level=Level.NONE,
        )

        self.engine.load(text)
        self.engine.start()
        self.text_buffer.set_text("")
        self.text_buffer.set_text(self.engine.text)
        self._render_text()
        self._update_live_metrics()
        self.continue_button.set_sensitive(False)
        self.continue_button.remove_css_class("suggested-action")
        self.text_view.grab_focus()

    def _show_error(self, message: str):
        dlg = Gtk.AlertDialog()
        dlg.set_message(message)
        dlg.set_buttons(["OK"])
        dlg.set_default_button(0)
        dlg.show(self)

    def _finish_training(self):
        if self.training_start_time is not None:
            self.training_duration = time.monotonic() - self.training_start_time
        self._stop_live_timer()
        self._hide_record_badge()

        if self.current_exercise is not None:
            metrics = self._compute_metrics()
            accuracy = metrics["accuracy"] if metrics["accuracy"] is not None else 0.0

            best = self.history.get_global_best()
            if best is None:
                self._current_run_is_record = True
            else:
                self._current_run_is_record = metrics["speed"] > best["speed"]

            self.history.add_result(
                exercise_id=self.current_exercise.id,
                exercise_title=self.current_exercise.title,
                speed=metrics["speed"],
                accuracy=accuracy,
                duration=metrics["elapsed"],
                errors=self.engine.total_errors,
            )

        if self._current_run_is_record:
            self.record_badge.set_visible(True)
            self._start_confetti()

        self.continue_button.set_sensitive(True)
        self.continue_button.add_css_class("suggested-action")
        self._show_done_label()
        self._render_text()
        self._update_live_metrics()
        self._update_today_duration()
        self._update_days_count()
        self.speed_chart.queue_draw()

    def _hide_record_badge(self):
        self.record_badge.set_visible(False)

    # ---------- Done label fade-in ----------

    def _show_done_label(self):
        self._stop_done_fade()
        self.done_label.set_opacity(0.0)
        self.done_label.set_visible(True)
        self._done_fade_timer = GLib.timeout_add(20, self._done_fade_tick)

    def _done_fade_tick(self):
        current = self.done_label.get_opacity()
        if current >= 1.0:
            self.done_label.set_opacity(1.0)
            self._done_fade_timer = None
            return False
        self.done_label.set_opacity(min(1.0, current + 0.05))
        return True

    def _stop_done_fade(self):
        if self._done_fade_timer is not None:
            GLib.source_remove(self._done_fade_timer)
            self._done_fade_timer = None

    def _hide_done_label(self):
        self._stop_done_fade()
        self.done_label.set_visible(False)
        self.done_label.set_opacity(1.0)

    # ---------- Confetti ----------

    def _start_confetti(self):
        colors = [
            (0.88, 0.75, 0.41),   # золотистый #e0be69
            (0.51, 0.80, 0.74),   # бирюзовый #83cdbd
            (0.44, 0.70, 0.85),   # голубой #6fb3d9
            (0.90, 0.60, 0.29),   # оранжевый #e69a4a
            (0.61, 0.81, 0.48),   # зелёный #9bcf7a
        ]
        width = self.confetti_area.get_width()
        if width <= 0:
            width = self.get_width()
        self._confetti_particles = []
        for _ in range(80):
            self._confetti_particles.append({
                "x": random.uniform(0, width),
                "y": random.uniform(-50, 0),
                "vx": random.uniform(-40, 40),
                "vy": random.uniform(80, 200),
                "color": random.choice(colors),
                "size": random.uniform(4, 8),
                "shape": random.choice(["circle", "rect"]),
            })
        self._stop_confetti_timer()
        self._confetti_timer = GLib.timeout_add(16, self._confetti_tick)

    def _confetti_tick(self):
        if not self._confetti_particles:
            self._confetti_timer = None
            self.confetti_area.queue_draw()
            return False
        height = self.confetti_area.get_height()
        gravity = 400.0
        dt = 0.016
        alive = []
        for p in self._confetti_particles:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["vy"] += gravity * dt
            if p["y"] < height + 20:
                alive.append(p)
        self._confetti_particles = alive
        self.confetti_area.queue_draw()
        return True

    def _stop_confetti_timer(self):
        if self._confetti_timer is not None:
            GLib.source_remove(self._confetti_timer)
            self._confetti_timer = None

    def _draw_confetti(self, area, cr, width, height):
        for p in self._confetti_particles:
            cr.set_source_rgb(*p["color"])
            if p["shape"] == "circle":
                cr.arc(p["x"], p["y"], p["size"] / 2, 0, 2 * math.pi)
                cr.fill()
            else:
                cr.rectangle(p["x"] - p["size"] / 2, p["y"] - p["size"] / 2,
                             p["size"], p["size"])
                cr.fill()

    # ---------- Live-метрики ----------

    def _start_live_timer(self):
        if self.timer_id is not None:
            return
        self.timer_id = GLib.timeout_add(200, self._tick)

    def _stop_live_timer(self):
        if self.timer_id is not None:
            GLib.source_remove(self.timer_id)
            self.timer_id = None

    def _tick(self):
        if not self.engine.is_active:
            self.timer_id = None
            return False
        self._update_live_metrics()
        self._record_speed_snapshot()
        return True

    def _record_speed_snapshot(self):
        elapsed = self._elapsed()
        if elapsed < 2.0:
            return
        typed = self.engine.position
        if typed < 10:
            return
        minutes = elapsed / 60.0
        speed = round(typed / minutes) if typed > 0 else 0
        self.speed_history.append((elapsed, speed))

    def _elapsed(self) -> float:
        if self.training_start_time is None:
            return 0.0
        if self.engine.is_active:
            return time.monotonic() - self.training_start_time
        return self.training_duration

    def _compute_metrics(self) -> dict:
        elapsed = self._elapsed()
        typed = self.engine.position
        errors = self.engine.total_errors
        minutes = elapsed / 60.0
        speed = round(typed / minutes) if minutes > 0 and typed > 0 else 0
        wpm = round((typed / 5.0) / minutes) if minutes > 0 and typed > 0 else 0
        attempts = typed + errors
        accuracy = (typed / attempts * 100.0) if attempts > 0 else None
        return {
            "elapsed": elapsed,
            "typed": typed,
            "errors": errors,
            "speed": speed,
            "wpm": wpm,
            "accuracy": accuracy,
        }

    def _update_live_metrics(self):
        m = self._compute_metrics()
        self.speed_label.set_text(str(m["speed"]))
        self.wpm_label.set_text(str(m["wpm"]))
        if m["accuracy"] is None:
            self.accuracy_label.set_text("—")
        else:
            self.accuracy_label.set_text(f"{m['accuracy']:.1f}%")
        self.time_label.set_text(self._format_time(m["elapsed"]))
        self.errors_label.set_text(str(m["errors"]))

        total = len(self.engine.text)
        self.progress_bar.set_fraction(m["typed"] / total if total > 0 else 0.0)

    def _update_today_duration(self):
        seconds = self.history.get_today_duration()
        total = int(seconds)
        self.today_label.set_text(f"{total // 60:02d}:{total % 60:02d}")

    def _update_days_count(self):
        days = self.history.get_total_days()
        self.days_label.set_text(str(days))

    @staticmethod
    def _format_time(seconds: float) -> str:
        total = int(seconds)
        return f"{total // 60:02d}:{total % 60:02d}"

    # ---------- Диалоги ----------

    def _on_history_clicked(self, _button):
        if self.engine.is_active and self.training_start_time is not None:
            return
        dialog = HistoryDialog(self, self.history, self.exercises)
        dialog.present()

    def _on_chart_clicked(self, _button):
        if self.engine.is_active and self.training_start_time is not None:
            return
        dialog = ChartDialog(self, self.history)
        dialog.present()

    def _on_key_stats_clicked(self, _button):
        if self.engine.is_active and self.training_start_time is not None:
            return
        from .key_stats_dialog import KeyStatsDialog
        dialog = KeyStatsDialog(self, self.key_stats)
        dialog.present()

    # ---------- Мини-график скорости ----------

    def _draw_speed_chart(self, area, cr, width, height):

        cr.set_source_rgb(0.137, 0.153, 0.184)
        cr.paint()

        if self.engine.is_active and self.training_start_time is not None:
            cr.set_source_rgb(0.61, 0.65, 0.67)
            cr.select_font_face("sans", 0, 0)
            cr.set_font_size(11)
            cr.move_to(8, height / 2 + 4)
            cr.show_text("График скорости появится после завершения")
            return

        if len(self.speed_history) < 2:
            cr.set_source_rgb(0.61, 0.65, 0.67)
            cr.select_font_face("sans", 0, 0)
            cr.set_font_size(11)
            cr.move_to(8, height / 2 + 4)
            cr.show_text("График скорости появится после завершения")
            return

        # Обрезка хвоста по последнему нажатию клавиши
        if (self._last_keypress_time is not None
                and self.training_start_time is not None):
            last_time = self._last_keypress_time - self.training_start_time
            cutoff = last_time + 0.5
            history = [(t, s) for t, s in self.speed_history if t <= cutoff]
            if len(history) < 2:
                history = self.speed_history
        else:
            history = self.speed_history

        margin_left = 36
        margin_right = 6
        margin_top = 6
        margin_bottom = 10
        plot_w = width - margin_left - margin_right
        plot_h = height - margin_top - margin_bottom

        times = [t for t, _ in history]
        speeds = [s for _, s in history]
        t_min = times[0]
        t_max = times[-1] if times[-1] > t_min else t_min + 1
        s_min = min(speeds) if speeds else 0
        s_max = max(speeds) if speeds else 10
        s_pad = max(1, (s_max - s_min) * 0.1)
        s_min -= s_pad
        s_max += s_pad
        if s_max <= s_min:
            s_max = s_min + 1

        def x_for(t):
            return margin_left + ((t - t_min) / (t_max - t_min)) * plot_w

        def y_for(s):
            return margin_top + plot_h - ((s - s_min) / (s_max - s_min)) * plot_h

        cr.set_line_width(1)
        cr.set_source_rgba(0.20, 0.23, 0.26, 0.6)
        for i in range(3):
            y = margin_top + (i / 2) * plot_h
            cr.move_to(margin_left, y)
            cr.line_to(margin_left + plot_w, y)
            cr.stroke()

        cr.set_source_rgb(0.61, 0.65, 0.67)
        cr.set_font_size(9)
        cr.move_to(4, margin_top + 4)
        cr.show_text(str(s_max))

        cr.set_source_rgb(0.22, 0.56, 0.24)   # травяной #388e3c
        cr.set_line_width(2)
        for i, (t, s) in enumerate(history):
            x = x_for(t)
            y = y_for(s)
            if i == 0:
                cr.move_to(x, y)
            else:
                cr.line_to(x, y)
        cr.stroke()

        # Tooltip при наведении мыши
        if self._mini_hover_x is not None and len(history) > 0:
            self._draw_speed_chart_tooltip(cr, width, height, margin_left, margin_right, margin_top, margin_bottom, history, x_for, y_for, plot_w)

    def _draw_speed_chart_tooltip(self, cr, width, height, margin_left, margin_right, margin_top, margin_bottom, history, x_for, y_for, plot_w):
        # Найти ближайшую точку по x
        best_i = min(range(len(history)), key=lambda i: abs(x_for(history[i][0]) - self._mini_hover_x))
        if abs(x_for(history[best_i][0]) - self._mini_hover_x) > plot_w / len(history) / 2 + 20:
            return

        t, s = history[best_i]
        x = x_for(t)

        # Вертикальная линия
        cr.set_source_rgba(1, 1, 1, 0.2)
        cr.set_line_width(1)
        cr.move_to(x, margin_top)
        cr.line_to(x, margin_top + (height - margin_top - margin_bottom))
        cr.stroke()

        # Текст
        time_str = self._format_time(t)
        lines = [f"Скорость: {s} симв./мин", f"Время: {time_str}"]

        cr.select_font_face("sans", 0, 0)
        cr.set_font_size(11)

        max_w = 0
        for line in lines:
            ext = cr.text_extents(line)
            max_w = max(max_w, ext.width)

        padding = 8
        line_h = 15
        box_w = max_w + padding * 2
        box_h = len(lines) * line_h + padding * 2

        bx = x + 12
        if bx + box_w > width - 10:
            bx = x - box_w - 12
        by = margin_top + 6

        # Фон
        cr.set_source_rgba(0.10, 0.12, 0.14, 0.95)
        cr.rectangle(bx, by, box_w, box_h)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.15)
        cr.set_line_width(1)
        cr.stroke()

        # Текст
        cr.set_source_rgb(0.95, 0.96, 0.96)
        for idx, line in enumerate(lines):
            cr.move_to(bx + padding, by + padding + (idx + 1) * line_h - 4)
            cr.show_text(line)

    def _on_speed_chart_motion(self, _controller, x, y):
        self._mini_hover_x = x
        self.speed_chart.queue_draw()

    def _on_speed_chart_leave(self, _controller):
        self._mini_hover_x = None
        self.speed_chart.queue_draw()

    # ---------- Рендер ----------

    def _render_text(self):
        start = self.text_buffer.get_start_iter()
        end = self.text_buffer.get_end_iter()
        self.text_buffer.remove_all_tags(start, end)

        for i in range(len(self.engine.text)):
            iter_start = self.text_buffer.get_iter_at_offset(i)
            iter_end = self.text_buffer.get_iter_at_offset(i + 1)
            state = self.engine.get_state(i)
            if state == CharState.CORRECT:
                self.text_buffer.apply_tag(self.tag_correct, iter_start, iter_end)
            elif state == CharState.ERROR:
                self.text_buffer.apply_tag(self.tag_error, iter_start, iter_end)
            elif state == CharState.CORRECTED:
                self.text_buffer.apply_tag(self.tag_corrected, iter_start, iter_end)

            if self.engine.is_active and i == self.engine.position:
                self.text_buffer.apply_tag(self.tag_current, iter_start, iter_end)

        self.text_buffer.apply_tag(self.tag_font,
                                   self.text_buffer.get_start_iter(),
                                   self.text_buffer.get_end_iter())

        if self.engine.is_active and self.engine.position < len(self.engine.text):
            iter_cur = self.text_buffer.get_iter_at_offset(self.engine.position)
            self.text_view.scroll_to_iter(iter_cur, 0.0, False, 0.0, 0.5)
