import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


class KeyStatsDialog(Gtk.Dialog):
    def __init__(self, parent, key_stats):
        super().__init__(transient_for=parent, modal=True)
        self.set_title("Тяжёлые клавиши")
        self.set_default_size(480, 520)
        self.key_stats = key_stats

        box = self.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        header.set_margin_start(12)
        header.set_margin_end(12)
        for text, expand in (("Клавиша", False), ("Ошибки", True), ("Доля", True)):
            label = Gtk.Label(label=text)
            label.add_css_class("dim-label")
            label.set_hexpand(expand)
            label.set_halign(Gtk.Align.START if not expand else Gtk.Align.END)
            header.append(label)
        box.append(header)

        self.list_box = Gtk.ListBox()
        self.list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.list_box.add_css_class("boxed-list")
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_child(self.list_box)
        box.append(scrolled)

        close_button = Gtk.Button(label="Закрыть")
        close_button.connect("clicked", lambda *_: self.close())
        close_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        close_row.set_halign(Gtk.Align.END)
        close_row.append(close_button)
        box.append(close_row)

        self._reload()

    def _reload(self):
        keys = self.key_stats.get_heavy_keys()
        if not keys:
            empty = Gtk.Label(label="Пока недостаточно данных. Наберите больше текста.")
            empty.add_css_class("dim-label")
            empty.set_margin_top(24)
            empty.set_margin_bottom(24)
            self.list_box.append(empty)
            return

        for k in keys:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            row.set_margin_top(4)
            row.set_margin_bottom(4)
            row.set_margin_start(12)
            row.set_margin_end(12)

            symbol = k["symbol"]
            if symbol == " ":
                symbol = "␣"
            elif symbol == "\n":
                symbol = "⏎"

            sym_label = Gtk.Label(label=symbol)
            sym_label.set_hexpand(False)
            sym_label.set_width_chars(4)

            errors_label = Gtk.Label(label=f'{int(round(k["errors"]))}')
            errors_label.set_hexpand(True)
            errors_label.set_halign(Gtk.Align.END)

            rate = k["rate"] * 100.0
            rate_label = Gtk.Label(label=f"{rate:.1f}%")
            rate_label.set_hexpand(True)
            rate_label.set_halign(Gtk.Align.END)

            # Цветовая индикация: зелёный < 10%, жёлтый < 25%, красный >= 25%
            if rate >= 25.0:
                rate_label.add_css_class("key-rate-high")
            elif rate >= 10.0:
                rate_label.add_css_class("key-rate-mid")
            else:
                rate_label.add_css_class("key-rate-low")

            row.append(sym_label)
            row.append(errors_label)
            row.append(rate_label)
            self.list_box.append(row)
