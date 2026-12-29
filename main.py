"""Interfaz Android (Kivy). Buildozer exige que el archivo se llame main.py."""
import os
import threading

os.environ.setdefault("KIVY_NO_ARGS", "1")

from kivy.app import App
from kivy.clock import Clock, mainthread
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.utils import escape_markup, get_color_from_hex as rgb, platform

from fnfopt import Optimizer, Options, __version__, theme
from fnfopt.core import human

ANDROID = platform == "android"
START_DIR = "/storage/emulated/0" if ANDROID else os.path.expanduser("~")
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
FONT = os.path.join(ASSETS, "Bungee-Regular.ttf")


def has_storage_access():
    if not ANDROID:
        return True
    from jnius import autoclass
    if autoclass("android.os.Build$VERSION").SDK_INT >= 30:
        return autoclass("android.os.Environment").isExternalStorageManager()
    from android.permissions import Permission, check_permission
    return check_permission(Permission.WRITE_EXTERNAL_STORAGE)


def ask_storage_access():
    if not ANDROID:
        return
    from jnius import autoclass
    if autoclass("android.os.Build$VERSION").SDK_INT >= 30:
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        Intent = autoclass("android.content.Intent")
        Settings = autoclass("android.provider.Settings")
        Uri = autoclass("android.net.Uri")
        intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION)
        intent.setData(Uri.parse("package:" + activity.getPackageName()))
        activity.startActivity(intent)
    else:
        from android.permissions import Permission, request_permissions
        request_permissions([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE])


def keep_screen_on(on):
    if not ANDROID:
        return
    from android.runnable import run_on_ui_thread
    from jnius import autoclass

    @run_on_ui_thread
    def apply():
        window = autoclass("org.kivy.android.PythonActivity").mActivity.getWindow()
        flag = autoclass("android.view.WindowManager$LayoutParams").FLAG_KEEP_SCREEN_ON
        if on:
            window.addFlags(flag)
        else:
            window.clearFlags(flag)

    apply()


def text(value="", size=14, color=theme.TEXT, title=False, align="left", **kw):
    """Etiqueta que ajusta su altura al texto."""
    if title:
        kw["font_name"] = FONT
    label = Label(text=value, font_size=f"{size}sp", color=rgb(color), size_hint_y=None,
                  halign=align, valign="middle", **kw)
    label.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
               texture_size=lambda w, v: setattr(w, "height", v[1]))
    return label


class Box(BoxLayout):
    """Caja con fondo redondeado, borde de color y sombra."""

    def __init__(self, fill=theme.CARD, edge=None, radius=16, **kw):
        kw.setdefault("orientation", "vertical")
        kw.setdefault("padding", dp(12))
        super().__init__(**kw)
        with self.canvas.before:
            Color(0, 0, 0, 0.45)
            self.shadow = RoundedRectangle(radius=[dp(radius)])
            self.edge_color = Color(*rgb(edge or fill))
            self.edge = RoundedRectangle(radius=[dp(radius)])
            self.fill_color = Color(*rgb(fill))
            self.fill = RoundedRectangle(radius=[dp(radius - 2)])
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *_):
        b = dp(2.5)
        self.shadow.pos, self.shadow.size = (self.x, self.y - dp(4)), self.size
        self.edge.pos, self.edge.size = self.pos, self.size
        self.fill.pos = (self.x + b, self.y + b)
        self.fill.size = (self.width - 2 * b, self.height - 2 * b)

    def paint(self, fill, edge=None):
        self.fill_color.rgba = rgb(fill)
        self.edge_color.rgba = rgb(edge or fill)

    def fit(self):
        self.size_hint_y = None
        self.bind(minimum_height=self.setter("height"))
        return self


class Tap(ButtonBehavior, Box):
    def on_state(self, _, state):
        self.opacity = 0.75 if state == "down" else 1


class BigButton(Tap):
    def __init__(self, label, color, height=60, size=20, **kw):
        super().__init__(fill=color, size_hint_y=None, height=dp(height), **kw)
        self.label = Label(text=label, font_name=FONT, font_size=f"{size}sp",
                           outline_width=dp(2), outline_color=(0, 0, 0, 1))
        self.add_widget(self.label)


class Meter(Widget):
    """Barra de progreso."""

    def __init__(self, **kw):
        super().__init__(size_hint_y=None, height=dp(16), **kw)
        self.value = 0.0
        with self.canvas:
            Color(*rgb(theme.CARD))
            self.back = RoundedRectangle(radius=[dp(8)])
            Color(*rgb(theme.GREEN))
            self.front = RoundedRectangle(radius=[dp(8)])
        self.bind(pos=self.set, size=self.set)

    def set(self, *args):
        if args and isinstance(args[0], (int, float)):
            self.value = min(1.0, max(0.0, args[0]))
        self.back.pos, self.back.size = self.pos, self.size
        self.front.pos = self.pos
        self.front.size = (self.width * self.value, self.height if self.value else 0)


class OptimizerApp(App):
    title = "Funkin Mod Optimizer"
    icon = os.path.join(ASSETS, "icon.png")

    def build(self):
        Window.clearcolor = rgb(theme.BG)
        self.source = ""
        self.profile = "equilibrado"
        self.optimizer = None
        self.cards = {}

        page = BoxLayout(orientation="vertical", size_hint_y=None,
                         padding=dp(16), spacing=dp(12))
        page.bind(minimum_height=page.setter("height"))

        header = BoxLayout(size_hint_y=None, height=dp(72), spacing=dp(12))
        header.add_widget(Image(source=self.icon, size_hint_x=None, width=dp(72)))
        names = BoxLayout(orientation="vertical", padding=(0, dp(6)))
        names.add_widget(text("FUNKIN MOD", 22, theme.PINK, title=True))
        names.add_widget(text("OPTIMIZER", 22, theme.CYAN, title=True))
        header.add_widget(names)
        page.add_widget(header)

        source = Tap(edge=theme.PURPLE, spacing=dp(4)).fit()
        source.add_widget(text("1. ELIGE TU MOD", 13, theme.PURPLE, title=True))
        self.source_label = text("Toca aquí: carpeta o .zip")
        source.add_widget(self.source_label)
        source.bind(on_release=lambda *_: self.pick())
        self.source_card = source
        page.add_widget(source)

        page.add_widget(text("2. MODO", 13, theme.YELLOW, title=True))
        for key, name, description, color in theme.PROFILE_CARDS:
            card = Tap(spacing=dp(2)).fit()
            card.add_widget(text(name.upper(), 16, color, title=True))
            card.add_widget(text(description, 13, theme.MUTED))
            card.bind(on_release=lambda _, k=key: self.set_profile(k))
            self.cards[key] = (card, color)
            page.add_widget(card)
        self.set_profile(self.profile)

        self.start_button = BigButton("¡OPTIMIZAR!", theme.PINK)
        self.start_button.bind(on_release=lambda *_: self.toggle())
        page.add_widget(self.start_button)
        self.meter = Meter()
        page.add_widget(self.meter)
        self.status = text("Tu mod original no se modifica.", 13, theme.MUTED, align="center")
        page.add_widget(self.status)

        self.results = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10))
        self.results.bind(minimum_height=self.results.setter("height"))
        page.add_widget(self.results)

        self.scroll = ScrollView(do_scroll_x=False)
        self.scroll.add_widget(page)
        return self.scroll

    def on_start(self):
        if not has_storage_access():
            self.status.text = ("Permite el acceso a archivos para leer tus mods. "
                                "Android no deja entrar a Android/data de otras apps.")
            ask_storage_access()

    def on_pause(self):
        return True

    def set_profile(self, key):
        if self.optimizer:
            return
        self.profile = key
        for name, (card, color) in self.cards.items():
            on = name == key
            card.paint(theme.CARD_ON if on else theme.CARD, color if on else theme.CARD)

    def pick(self):
        if self.optimizer:
            return
        if not has_storage_access():
            ask_storage_access()
            return
        box = BoxLayout(orientation="vertical", spacing=dp(10))
        chooser = FileChooserListView(
            path=START_DIR, show_hidden=True,
            filters=[lambda folder, name: name.lower().endswith(".zip") or os.path.isdir(name)])
        box.add_widget(chooser)
        box.add_widget(text("Toca una carpeta para entrar y luego «Usar carpeta», "
                            "o marca un .zip y toca «Usar ZIP».", 12, theme.MUTED))
        buttons = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        popup = Popup(title="ELEGIR MOD", title_font=FONT, separator_color=rgb(theme.PINK),
                      content=box, size_hint=(0.96, 0.94))

        def use(path):
            if path:
                self.source = path
                self.source_label.text = path
                popup.dismiss()

        def use_zip(*_):
            zips = [p for p in chooser.selection if p.lower().endswith(".zip")]
            use(zips[0] if zips else None)

        for name, color, action in (("Usar ZIP", theme.PURPLE, use_zip),
                                    ("Usar carpeta", theme.GREEN, lambda *_: use(chooser.path)),
                                    ("Cerrar", theme.CARD_ON, lambda *_: popup.dismiss())):
            b = BigButton(name, color, height=48, size=12)
            b.bind(on_release=action)
            buttons.add_widget(b)
        box.add_widget(buttons)
        popup.open()

    def toggle(self):
        if self.optimizer:
            self.optimizer.cancel.set()
            self.status.text = "Cancelando…"
            return
        if not self.source:
            self.status.text = "Primero elige un mod."
            return
        if os.path.realpath(self.source) == os.path.realpath(START_DIR):
            self.status.text = "Elige la carpeta del mod, no todo el almacenamiento."
            return
        self.optimizer = Optimizer(Options(profile=self.profile), self.progress)
        self.start_button.label.text = "CANCELAR"
        self.start_button.paint(theme.CARD_ON, theme.PINK)
        self.results.clear_widgets()
        self.status.text = "Preparando…"
        self.meter.set(0)
        keep_screen_on(True)
        threading.Thread(target=self.work, args=(self.optimizer, self.source), daemon=True).start()

    def work(self, optimizer, source):
        try:
            self.finish(optimizer.run(source), "")
        except Exception as e:
            self.finish(None, f"Error: {e}")

    @mainthread
    def progress(self, done, total, name):
        self.meter.set(done / max(total, 1))
        self.status.text = f"{done}/{total}  {os.path.basename(name)}"

    @mainthread
    def finish(self, report, error):
        self.optimizer = None
        self.start_button.label.text = "¡OPTIMIZAR!"
        self.start_button.paint(theme.PINK)
        keep_screen_on(False)
        if error:
            self.status.text = error
            return
        if report.cancelled:
            self.status.text = "Cancelado. No se guardó nada."
            return
        self.status.text = "¡Listo!"
        score = Box(edge=theme.GREEN, spacing=dp(4)).fit()
        score.add_widget(text(f"-{report.saved_percent:.1f}%", 40, theme.GREEN,
                              title=True, align="center"))
        score.add_widget(text(f"{human(report.before)}  >  {human(report.after)}", 16, align="center"))
        self.results.add_widget(score)
        detail = Box().fit()
        # Kivy no puede dibujar textos enormes en una sola textura.
        detail.add_widget(text(escape_markup(report.text()[:3500]), 12, theme.MUTED, markup=True))
        self.results.add_widget(detail)
        Clock.schedule_once(lambda _: self.scroll.scroll_to(score), 0.2)


if __name__ == "__main__":
    OptimizerApp().run()
