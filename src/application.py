import os
import sys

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
        settings.set_property("gtk-interface-color-scheme", Gtk.InterfaceColorScheme.DARK)

        css_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data",
            "style.css",
        )
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(css_path)
        except Exception as e:
            print(f"Не удалось загрузить CSS {css_path}: {e}", file=sys.stderr)
            return
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def do_activate(self):
        win = RytmografWindow(application=self)
        win.present()
