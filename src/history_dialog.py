import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


class HistoryDialog(Gtk.Dialog):
    def __init__(self, parent, history_db, exercises):
        super().__init__(transient_for=parent, modal=True)
        self.set_title("История тренировок")
        self.set_default_size(640, 520)
        self.history_db = history_db
        self.exercises = exercises

        box = self.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        filter_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        filter_label = Gtk.Label(label="Упражнение:")
        self.filter_dropdown = Gtk.DropDown()
        self.filter_dropdown.set_hexpand(True)
        self.filter_dropdown.connect("notify::selected", self._on_filter_changed)
        filter_row.append(filter_label)
        filter_row.append(self.filter_dropdown)
        box.append(filter_row)

        self.list_box = Gtk.ListBox()
        self.list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.list_box.add_css_class("boxed-list")
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_child(self.list_box)
        box.append(scrolled)

        buttons_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.clear_button = Gtk.Button(label="Очистить историю")
        self.clear_button.add_css_class("destructive-action")
        self.clear_button.connect("clicked", self._on_clear_clicked)
        close_button = Gtk.Button(label="Закрыть")
        close_button.connect("clicked", lambda *_: self.close())
        buttons_row.append(self.clear_button)
        buttons_row.append(close_button)
        box.append(buttons_row)

        self._populate_filter()
        self._reload()

    def _populate_filter(self):
        labels = Gtk.StringList()
        labels.append("Все упражнения")
        for ex in self.exercises:
            labels.append(ex.title)
        self.filter_dropdown.set_model(labels)
        self.filter_dropdown.set_selected(0)

    def _on_filter_changed(self, dropdown, _pspec):
        self._reload()

    def _current_exercise_id(self):
        idx = self.filter_dropdown.get_selected()
        if idx <= 0:
            return None
        return self.exercises[idx - 1].id

    def _reload(self):
        # Удалить все строки
        child = self.list_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.list_box.remove(child)
            child = next_child

        results = self.history_db.get_results(exercise_id=self._current_exercise_id(), limit=50)
        if not results:
            empty = Gtk.Label(label="Пока нет завершённых тренировок.")
            empty.add_css_class("dim-label")
            empty.set_margin_top(24)
            empty.set_margin_bottom(24)
            self.list_box.append(empty)
            return

        for r in results:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            row.set_margin_top(6)
            row.set_margin_bottom(6)
            row.set_margin_start(12)
            row.set_margin_end(12)

            title = Gtk.Label(label=r["exercise_title"])
            title.set_hexpand(True)
            title.set_halign(Gtk.Align.START)

            speed = Gtk.Label(label=f'{r["speed"]} симв./мин')
            speed.add_css_class("accent")

            accuracy = Gtk.Label(label=f'{r["accuracy"]:.1f}%')

            date = Gtk.Label(label=r["date"][:16].replace("T", " "))
            date.add_css_class("dim-label")

            row.append(title)
            row.append(speed)
            row.append(accuracy)
            row.append(date)
            self.list_box.append(row)

    def _on_clear_clicked(self, _button):
        dialog = Gtk.AlertDialog()
        dialog.set_message("Очистить всю историю тренировок?")
        dialog.set_detail("Это действие нельзя отменить.")
        dialog.set_buttons(["Отмена", "Очистить"])
        dialog.set_cancel_button(0)
        dialog.set_default_button(0)

        def on_choice(source, result):
            try:
                choice = source.choose_finish(result)
            except Exception:
                return
            if choice == 1:
                self.history_db.clear()
                self._reload()

        dialog.choose(self, None, on_choice)
