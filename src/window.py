import os
import random
import sys
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from .chart_dialog import ChartDialog
from .history_db import HistoryDB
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
        self.engine = TypingEngine()
        self.exercises = scan()
        self.current_exercise = None

        self.training_start_time = None
        self.training_duration = 0.0
        self.timer_id = None
        self._last_keycode = None
        self._last_key_time = 0.0
        self._current_run_is_record = False
        self.speed_history = []
        self._last_keypress_time = None

        self._build_ui()
        self._apply_settings()
        self._install_key_controller()
        self._load_random_exercise()
        self._update_live_metrics()
        self._update_today_duration()

        self.connect("close-request", self._on_close_request)

        if self.settings.window_maximized:
            self.maximize()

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
        self.history.close()
        return False

    # ---------- UI ----------

    def _build_ui(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(16)
        box.set_margin_bottom(16)
        box.set_margin_start(16)
        box.set_margin_end(16)

        header = Gtk.Label(label="Rytmograf")
        header.add_css_class("title-2")
        box.append(header)

        options_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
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

        box.append(options_row)

        live_panel = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)
        live_panel.add_css_class("live-panel")
        self.speed_label = self._make_metric(live_panel, "Скорость (симв./мин)", "metric-cpm")
        self.wpm_label = self._make_metric(live_panel, "Скорость (слов/мин)", "metric-wpm")
        self.accuracy_label = self._make_metric(live_panel, "Точность", "metric-accuracy")
        self.time_label = self._make_metric(live_panel, "Время")
        self.errors_label = self._make_metric(live_panel, "Ошибки", "metric-errors")
        self.today_label = self._make_metric(live_panel, "Сегодня")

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

        self.tag_correct = self.text_buffer.create_tag("correct", foreground="#e8ecef")
        self.tag_error = self.text_buffer.create_tag(
            "error", foreground="#e47777"
        )
        self.tag_corrected = self.text_buffer.create_tag(
            "corrected", foreground="#e0be69"
        )
        self.tag_current = self.text_buffer.create_tag(
            "current", underline=Pango.Underline.SINGLE
        )

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_child(self.text_view)
        box.append(scrolled)

        self.speed_chart = Gtk.DrawingArea()
        self.speed_chart.set_content_height(60)
        self.speed_chart.set_hexpand(True)
        self.speed_chart.set_draw_func(self._draw_speed_chart)
        box.append(self.speed_chart)

        buttons_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.start_button = Gtk.Button(label="Начать")
        self.start_button.add_css_class("suggested-action")
        self.start_button.connect("clicked", self._on_start_clicked)
        self.reset_button = Gtk.Button(label="Сбросить")
        self.reset_button.connect("clicked", self._on_reset_clicked)
        self.another_button = Gtk.Button(label="Другой текст")
        self.another_button.connect("clicked", self._on_another_clicked)
        self.history_button = Gtk.Button(label="История")
        self.history_button.connect("clicked", self._on_history_clicked)
        self.chart_button = Gtk.Button(label="График")
        self.chart_button.connect("clicked", self._on_chart_clicked)
        buttons_row.append(self.start_button)
        buttons_row.append(self.reset_button)
        buttons_row.append(self.another_button)
        buttons_row.append(self.history_button)
        buttons_row.append(self.chart_button)
        box.append(buttons_row)

        self.set_child(box)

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

    # ---------- Тексты ----------

    def _load_random_exercise(self) -> bool:
        if not self.exercises:
            self.current_exercise = None
            self.engine.load("")
            self.text_buffer.set_text("Положите .txt файлы в " + texts_dir())
            self._update_live_metrics()
            return False

        self.current_exercise = random.choice(self.exercises)
        self.engine.load(self.current_exercise.text)
        self.text_buffer.set_text(self.engine.text)
        self._render_text()
        self._update_live_metrics()
        return True

    # ---------- Обработка клавиш ----------

    def _install_key_controller(self):
        controller = Gtk.EventControllerKey()
        controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        controller.connect("key-pressed", self._on_key_pressed)
        self.add_controller(controller)

    def _on_key_pressed(self, _controller, keyval, keycode, state):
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
        if finished:
            self._finish_training()
        else:
            self._render_text()
            self._update_live_metrics()

        return True

    # ---------- Тренировка ----------

    def _start_current(self):
        self._hide_record_badge()
        self._current_run_is_record = False
        self.speed_history = []
        self._last_keypress_time = None
        self.speed_chart.queue_draw()
        self.engine.start()
        self.training_start_time = None
        self.training_duration = 0.0
        self.start_button.set_sensitive(False)
        self.start_button.set_label("Печать…")
        self._render_text()
        self._update_live_metrics()
        self.text_view.grab_focus()

    def _on_start_clicked(self, _button):
        if not self.exercises:
            return
        if not self.engine.is_active and self.engine.position > 0:
            # Тренировка была завершена — берём новый случайный текст и стартуем
            if not self._load_random_exercise():
                return
        self._start_current()

    def _on_reset_clicked(self, _button):
        self._stop_live_timer()
        self.training_start_time = None
        self.training_duration = 0.0
        self._current_run_is_record = False
        self.speed_history = []
        self._last_keypress_time = None
        self.speed_chart.queue_draw()
        self._hide_record_badge()
        self.start_button.set_sensitive(True)
        self.start_button.set_label("Начать")
        self._load_random_exercise()

    def _on_another_clicked(self, _button):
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
        self.start_button.set_sensitive(True)
        self.start_button.set_label("Начать")
        self._load_random_exercise()

    def _finish_training(self):
        if self.training_start_time is not None:
            self.training_duration = time.monotonic() - self.training_start_time
        self._stop_live_timer()

        if self.current_exercise is not None:
            metrics = self._compute_metrics()
            accuracy = metrics["accuracy"] if metrics["accuracy"] is not None else 0.0

            best = self.history.get_global_best()
            if best is None:
                self._current_run_is_record = True
            else:
                is_speed_record = metrics["speed"] > best["speed"]
                is_acc_record = accuracy > best["accuracy"]
                is_equal_speed_better_acc = (
                    metrics["speed"] == best["speed"]
                    and accuracy > best["accuracy"]
                )
                self._current_run_is_record = (
                    is_speed_record or is_acc_record or is_equal_speed_better_acc
                )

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

        self.start_button.set_sensitive(True)
        self.start_button.set_label("Начать")
        self._render_text()
        self._update_live_metrics()
        self._update_today_duration()

    def _hide_record_badge(self):
        self.record_badge.set_visible(False)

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
        if elapsed <= 0:
            return
        typed = self.engine.position
        minutes = elapsed / 60.0
        speed = round(typed / minutes) if typed > 0 else 0
        self.speed_history.append((elapsed, speed))
        self.speed_chart.queue_draw()

    def _draw_speed_chart(self, area, cr, width, height):
        cr.set_source_rgb(0.137, 0.153, 0.184)
        cr.paint()

        if len(self.speed_history) < 2:
            cr.set_source_rgb(0.61, 0.65, 0.67)
            cr.select_font_face("sans", 0, 0)
            cr.set_font_size(11)
            cr.move_to(8, height / 2 + 4)
            cr.show_text("График скорости появится во время набора")
            return

        margin_left = 36
        margin_right = 6
        margin_top = 6
        margin_bottom = 10
        plot_w = width - margin_left - margin_right
        plot_h = height - margin_top - margin_bottom

        # Обрезаем "хвост", где скорость стабильна (разница < 2 симв./мин)
        if not self.speed_history:
            return

        # Ищем последний момент, где скорость изменилась значимо (на 5+)
        # и обрезаем график по нему
        trimmed = list(self.speed_history)
        last_change_index = len(trimmed) - 1
        for i in range(len(trimmed) - 1, 0, -1):
            if abs(trimmed[i][1] - trimmed[i - 1][1]) >= 5:
                last_change_index = i
                break

        # Оставляем данные до последнего изменения (включительно)
        trimmed = trimmed[:last_change_index + 1]

        if len(trimmed) < 2:
            trimmed = self.speed_history[:max(2, len(self.speed_history))]

        times = [t for t, _ in trimmed]
        speeds = [s for _, s in trimmed]
        t_min = times[0]
        t_max = times[-1] if times[-1] > t_min else t_min + 1
        s_max = max(speeds) if max(speeds) > 0 else 10

        def x_for(t):
            return margin_left + ((t - t_min) / (t_max - t_min)) * plot_w

        def y_for(s):
            return margin_top + plot_h - (s / s_max) * plot_h

        # Сетка
        cr.set_line_width(1)
        cr.set_source_rgba(0.20, 0.23, 0.26, 0.6)
        for i in range(3):
            y = margin_top + (i / 2) * plot_h
            cr.move_to(margin_left, y)
            cr.line_to(margin_left + plot_w, y)
            cr.stroke()

        # Подпись максимума
        cr.set_source_rgb(0.61, 0.65, 0.67)
        cr.set_font_size(9)
        cr.move_to(4, margin_top + 4)
        cr.show_text(str(s_max))

        # Линия
        cr.set_source_rgb(0.51, 0.80, 0.74)
        cr.set_line_width(2)
        for i, (t, s) in enumerate(self.speed_history):
            x = x_for(t)
            y = y_for(s)
            if i == 0:
                cr.move_to(x, y)
            else:
                cr.line_to(x, y)
        cr.stroke()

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

    @staticmethod
    def _format_time(seconds: float) -> str:
        total = int(seconds)
        return f"{total // 60:02d}:{total % 60:02d}"

    # ---------- Диалоги ----------

    def _on_history_clicked(self, _button):
        if self.engine.is_active:
            return
        dialog = HistoryDialog(self, self.history, self.exercises)
        dialog.present()

    def _on_chart_clicked(self, _button):
        if self.engine.is_active:
            return
        dialog = ChartDialog(self, self.history)
        dialog.present()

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



