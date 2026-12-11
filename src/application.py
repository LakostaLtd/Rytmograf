import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk

from .window import RytmografWindow


class RytmografApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.rytmograf")

    def do_startup(self):
        Gtk.Application.do_startup(self)
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-application-prefer-dark-theme", True)

        css = """
        .record-badge {
            background: rgba(224, 190, 105, 0.15);
            color: #e0be69;
            border: 1px solid rgba(224, 190, 105, 0.45);
            border-radius: 999px;
            padding: 4px 12px;
            font-size: 11px;
            font-weight: bold;
            letter-spacing: 1px;
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def do_activate(self):
        win = RytmografWindow(application=self)
        win.present()
