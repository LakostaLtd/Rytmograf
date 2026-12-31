import math
from datetime import datetime, timedelta

import gi
import cairo

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk

PERIODS = [
    ("day", "День", 0),
    ("10days", "10 дней", 9),
    ("month", "Месяц", 29),
    ("all", "За всё время", None),
]


class ChartDialog(Gtk.Dialog):
    def __init__(self, parent, history_db):
        super().__init__(transient_for=parent, modal=True)
        self.set_title("График прогресса")
        self.set_default_size(760, 520)
        self.history_db = history_db
        self.period = "10days"
        self.hover_x = None
        self.hover_y = None
        self.data = []
        self.show_speed = True
        self.show_accuracy = True
        self.show_trend = False

        box = self.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        periods_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.period_buttons = {}
        for key, label, _days in PERIODS:
            btn = Gtk.ToggleButton(label=label)
            btn.connect("toggled", self._on_period_toggled, key)
            periods_row.append(btn)
            self.period_buttons[key] = btn
        box.append(periods_row)

        legend = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        speed_legend = Gtk.Label()
        speed_legend.set_markup(
            '<span foreground="#388e3c">●</span> CPM'
        )

        acc_legend = Gtk.Label()
        acc_legend.set_markup(
            '<span foreground="#454b52">●</span> Точность, %'
        )
        trend_legend = Gtk.Label()
        trend_legend.set_markup(
            '<span foreground="#e0be69">●</span> Тренд скорости'
        )
        self.show_speed_check = Gtk.CheckButton(label="Скорость")
        self.show_speed_check.set_active(True)
        self.show_speed_check.connect("toggled", self._on_speed_toggled)
        self.show_accuracy_check = Gtk.CheckButton(label="Точность")
        self.show_accuracy_check.set_active(True)
        self.show_accuracy_check.connect("toggled", self._on_accuracy_toggled)
        self.show_trend_check = Gtk.CheckButton(label="Тренд")
        self.show_trend_check.set_active(False)
        self.show_trend_check.connect("toggled", self._on_trend_toggled)
        legend.append(speed_legend)
        legend.append(acc_legend)
        legend.append(trend_legend)
        legend.append(self.show_speed_check)
        legend.append(self.show_accuracy_check)
        legend.append(self.show_trend_check)
        box.append(legend)

        self.area = Gtk.DrawingArea()
        self.area.set_vexpand(True)
        self.area.set_draw_func(self._draw)
        self.area.set_hexpand(True)

        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        motion.connect("leave", self._on_leave)
        self.area.add_controller(motion)

        box.append(self.area)

        save_button = Gtk.Button(label="Сохранить SVG")
        save_button.connect("clicked", self._on_save_clicked)
        close_button = Gtk.Button(label="Закрыть")
        close_button.connect("clicked", lambda *_: self.close())
        close_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        close_row.set_halign(Gtk.Align.END)
        close_row.append(save_button)
        close_row.append(close_button)
        box.append(close_row)

        self._set_period("10days")

    def _on_period_toggled(self, button, key):
        if button.get_active():
            for k, b in self.period_buttons.items():
                if k != key:
                    b.set_active(False)
            self._set_period(key)

    def _set_period(self, key):
        self.period = key
        self.period_buttons[key].set_active(True)
        self._reload()

    def _reload(self):
        days = next((d for k, _l, d in PERIODS if k == self.period), 9)

        if days is None:
            raw = self.history_db.get_all_results()
        else:
            start_of_today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            since = (start_of_today - timedelta(days=days)).isoformat(timespec="seconds")
            raw = self.history_db.get_results_since(since)

        self.data = self._m4_downsample(raw, max_points=800)

        if self.period == "day":
            self.show_trend_check.set_sensitive(False)
        else:
            self.show_trend_check.set_sensitive(True)

        self.area.queue_draw()

    @staticmethod
    def _aggregate_by_week(items):
        buckets = {}
        for item in items:
            try:
                dt = datetime.fromisoformat(item["date"])
            except ValueError:
                continue
            week_start = (dt - timedelta(days=dt.weekday())).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            key = week_start.date().isoformat()
            b = buckets.setdefault(key, {"speed": 0, "accuracy": 0.0, "count": 0})
            b["speed"] += item["speed"]
            b["accuracy"] += item["accuracy"]
            b["count"] += 1
        result = []
        for week_key in sorted(buckets):
            b = buckets[week_key]
            result.append({
                "date": week_key + "T00:00:00",
                "speed": round(b["speed"] / b["count"]),
                "accuracy": b["accuracy"] / b["count"],
                "aggregated": True,
                "count": b["count"],
            })
        return result

    @staticmethod
    def _m4_downsample(data, max_points=800):
        if len(data) <= max_points:
            return data

        # 4 точки на ведро (first, last, min, max)
        bucket_count = max(1, max_points // 4)
        bucket_size = len(data) / bucket_count
        result = []
        seen = set()

        for b in range(bucket_count):
            start = int(b * bucket_size)
            end = int((b + 1) * bucket_size)
            if start >= len(data):
                break
            if end <= start:
                continue
            bucket = data[start:end]
            if not bucket:
                continue

            first = bucket[0]
            last = bucket[-1]
            min_point = min(bucket, key=lambda d: d["speed"])
            max_point = max(bucket, key=lambda d: d["speed"])

            for p in (first, last, min_point, max_point):
                key = p["date"]
                if key not in seen:
                    seen.add(key)
                    result.append(p)

        result.sort(key=lambda d: d["date"])
        return result


    def _on_motion(self, _controller, x, y):
        self.hover_x = x
        self.hover_y = y
        self.area.queue_draw()

    def _on_leave(self, _controller):
        self.hover_x = None
        self.hover_y = None
        self.area.queue_draw()

    def _on_save_clicked(self, _button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Сохранить график как SVG")
        dialog.set_initial_name("rytmograf_chart.svg")
        svg_filter = Gtk.FileFilter()
        svg_filter.set_name("SVG files")
        svg_filter.add_suffix("svg")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(svg_filter)
        dialog.set_filters(filters)
        dialog.save(self, None, self._on_save_finished)

    def _on_save_finished(self, dialog, result):
        try:
            file = dialog.save_finish(result)
        except GLib.Error:
            return
        if file is None:
            return
        path = file.get_path()
        if path is None:
            return
        if not path.lower().endswith(".svg"):
            path += ".svg"

        try:
            surface = cairo.SVGSurface(path, 1600, 1000)
            cr = cairo.Context(surface)
            self._draw(None, cr, 1600, 1000)
            surface.finish()
        except Exception as e:
            dlg = Gtk.AlertDialog()
            dlg.set_message(f"Не удалось сохранить: {e}")
            dlg.set_buttons(["OK"])
            dlg.set_default_button(0)
            dlg.show(self)

    def _on_accuracy_toggled(self, checkbox):
        self.show_accuracy = checkbox.get_active()
        self.area.queue_draw()

    def _on_speed_toggled(self, checkbox):
        self.show_speed = checkbox.get_active()
        self.area.queue_draw()

    def _on_trend_toggled(self, checkbox):
        self.show_trend = checkbox.get_active()
        self.area.queue_draw()

    # ---------- Отрисовка ----------

    def _draw(self, area, cr, width, height):
        # Фон
        cr.set_source_rgb(0.137, 0.153, 0.184)  # #23272f
        cr.paint()

        if not self.data:
            cr.set_source_rgb(0.61, 0.65, 0.67)
            cr.select_font_face("sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(14)
            text = "За выбранный период нет тренировок"
            ext = cr.text_extents(text)
            cr.move_to((width - ext.width) / 2, height / 2)
            cr.show_text(text)
            return

        margin = {"top": 20, "right": 50, "bottom": 40, "left": 50}
        plot_w = width - margin["left"] - margin["right"]
        plot_h = height - margin["top"] - margin["bottom"]

        speeds = [d["speed"] for d in self.data]
        accs = [d["accuracy"] for d in self.data]

        global_best = self.history_db.get_global_best()
        global_max_speed = global_best["speed"] if global_best is not None else 0

        max_speed = max(10, math.ceil(max(max(speeds), global_max_speed) / 20) * 20)
        min_acc = max(0, math.floor(min(accs) / 10) * 10 - 5)
        max_acc = 100

        n = len(self.data)

        def x_for(i):
            if n == 1:
                return margin["left"] + plot_w / 2
            return margin["left"] + (i / (n - 1)) * plot_w

        def y_speed(v):
            return margin["top"] + plot_h - (v / max_speed) * plot_h

        def y_acc(v):
            return margin["top"] + plot_h - ((v - min_acc) / (max_acc - min_acc)) * plot_h

        # Сетка
        cr.set_line_width(1)
        for i in range(5):
            t = i / 4
            y = margin["top"] + plot_h - t * plot_h
            cr.set_source_rgba(0.20, 0.23, 0.26, 0.6)
            cr.move_to(margin["left"], y)
            cr.line_to(margin["left"] + plot_w, y)
            cr.stroke()

            cr.set_source_rgb(0.61, 0.65, 0.67)
            cr.select_font_face("sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(10)
            speed_val = round(t * max_speed)
            ext = cr.text_extents(str(speed_val))
            cr.move_to(margin["left"] - 8 - ext.width, y + 3)
            cr.show_text(str(speed_val))

            acc_val = round(min_acc + t * (max_acc - min_acc))
            text = f"{acc_val}%"
            cr.move_to(margin["left"] + plot_w + 8, y + 3)
            cr.show_text(text)

        # Оси
        cr.set_source_rgb(0.20, 0.23, 0.26)
        cr.move_to(margin["left"], margin["top"])
        cr.line_to(margin["left"], margin["top"] + plot_h)
        cr.line_to(margin["left"] + plot_w, margin["top"] + plot_h)
        cr.stroke()

        # Подписи дат
        label_step = max(1, math.ceil(n / 6))
        cr.set_source_rgb(0.61, 0.65, 0.67)
        cr.set_font_size(10)
        for i in range(n):
            if i % label_step != 0 and i != n - 1:
                continue
            date_str = self.data[i]["date"][:10]
            try:
                d = datetime.fromisoformat(date_str)
                label = d.strftime("%d.%m")
            except ValueError:
                label = date_str
            ext = cr.text_extents(label)
            cr.move_to(x_for(i) - ext.width / 2, height - 12)
            cr.show_text(label)

        # Линии
        def draw_series(y_func, color, line_width=2):
            cr.set_source_rgb(*color)
            cr.set_line_width(line_width)
            for i, d in enumerate(self.data):
                x = x_for(i)
                y = y_func(d["speed"] if y_func is y_speed else d["accuracy"])
                if i == 0:
                    cr.move_to(x, y)
                else:
                    cr.line_to(x, y)
            cr.stroke()

        if self.show_speed:
            draw_series(y_speed, (0.22, 0.56, 0.24), line_width=2)   # травяной #388e3c
        if self.show_accuracy:
            draw_series(y_acc, (0.27, 0.29, 0.32), line_width=1)     # тёмно-серый #454b52

        # Горизонтальная линия по глобальному максимуму скорости
        max_speed_y = y_speed(global_max_speed if global_max_speed > 0 else max(speeds))
        cr.set_source_rgba(0.89, 0.47, 0.47, 0.7)
        cr.set_line_width(1)
        cr.move_to(margin["left"], max_speed_y)
        cr.line_to(margin["left"] + plot_w, max_speed_y)
        cr.stroke()

        # Линия тренда (скользящее среднее, окно 5) — только скорость, кроме "day"
        if self.show_trend and self.period != "day" and len(speeds) >= 2:
            window = min(5, len(speeds))
            trend_speeds = []
            for i in range(len(speeds)):
                start_idx = max(0, i - window + 1)
                window_slice = speeds[start_idx:i + 1]
                trend_speeds.append(sum(window_slice) / len(window_slice))
            cr.set_source_rgb(0.88, 0.75, 0.41)  # золотистый #e0be69
            cr.set_line_width(1)
            for i, s in enumerate(trend_speeds):
                x = x_for(i)
                y = y_speed(s)
                if i == 0:
                    cr.move_to(x, y)
                else:
                    cr.line_to(x, y)
            cr.stroke()

        # Ступенчатый график рекорда (running maximum) для "Месяц" и "За всё время"
        if self.period in ("month", "all") and len(speeds) >= 2:
            running_max = []
            current_max = 0
            for s in speeds:
                if s > current_max:
                    current_max = s
                running_max.append(current_max)
            cr.set_source_rgb(0.44, 0.70, 0.85)  # голубоватый #6fb3d9
            cr.set_line_width(1)
            prev_y = y_speed(running_max[0])
            cr.move_to(x_for(0), prev_y)
            for i in range(1, len(running_max)):
                x = x_for(i)
                y = y_speed(running_max[i])
                cr.line_to(x, prev_y)  # горизонтально
                cr.line_to(x, y)       # вертикально (ступенька)
                prev_y = y
            cr.stroke()

        # Точки: сначала точность (нижний слой), затем скорость (верхний)
        if self.show_accuracy:
            for i, d in enumerate(self.data):
                x = x_for(i)
                cr.set_source_rgb(0.27, 0.29, 0.32)
                cr.arc(x, y_acc(d["accuracy"]), 1, 0, 2 * math.pi)
                cr.fill()

        if self.show_speed:
            for i, d in enumerate(self.data):
                x = x_for(i)
                cr.set_source_rgb(0.22, 0.56, 0.24)
                cr.arc(x, y_speed(d["speed"]), 1, 0, 2 * math.pi)
                cr.fill()

        # Tooltip
        if self.hover_x is not None and n > 0:
            self._draw_tooltip(cr, width, height, margin, plot_w, n, x_for, y_speed, y_acc)

    def _draw_tooltip(self, cr, width, height, margin, plot_w, n, x_for, y_speed, y_acc):
        best_i = min(range(n), key=lambda i: abs(x_for(i) - self.hover_x))
        if abs(x_for(best_i) - self.hover_x) > plot_w / n / 2 + 20:
            return

        d = self.data[best_i]
        x = x_for(best_i)

        # Перекрестие: вертикальная линия на x + горизонтальная на уровне точности
        cr.set_source_rgba(1, 1, 1, 0.2)
        cr.set_line_width(1)
        cr.move_to(x, margin["top"])
        cr.line_to(x, margin["top"] + (height - margin["top"] - margin["bottom"]))
        cr.stroke()

        if self.hover_y is not None:
            cr.set_source_rgba(1, 1, 1, 0.2)
            cr.set_line_width(1)
            cr.move_to(margin["left"], self.hover_y)
            cr.line_to(margin["left"] + plot_w, self.hover_y)
            cr.stroke()

        date_str = d["date"][:10]
        try:
            dt = datetime.fromisoformat(date_str)
            date_label = dt.strftime("%d.%m.%Y")
        except ValueError:
            date_label = date_str

        lines = [date_label]
        if d.get("aggregated"):
            if self.period == "all":
                lines.append(f"Среднее за неделю · {d['count']}")
            else:
                lines.append(f"Среднее за день · {d['count']}")
        lines.append(f"CPM: {d['speed']}")
        lines.append(f"Точность: {d['accuracy']:.1f}%")

        cr.select_font_face("sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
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
        by = margin["top"] + 10

        cr.set_source_rgba(0.10, 0.12, 0.14, 0.95)
        cr.rectangle(bx, by, box_w, box_h)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.15)
        cr.set_line_width(1)
        cr.stroke()

        cr.set_source_rgb(0.95, 0.96, 0.96)
        for idx, line in enumerate(lines):
            cr.move_to(bx + padding, by + padding + (idx + 1) * line_h - 4)
            cr.show_text(line)
