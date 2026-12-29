"""Interfaz de escritorio (Tkinter). Con argumentos funciona como línea de comandos."""
import multiprocessing
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from fnfopt import Optimizer, Options, __version__, ffmpeg, theme
from fnfopt.core import human

# PyInstaller descomprime los datos en sys._MEIPASS.
ASSETS = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "assets")
FONT = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


def rounded(canvas, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


class Card(tk.Canvas):
    """Tarjeta o botón redondeado y clicable."""

    def __init__(self, parent, title, subtitle="", color=theme.PINK, command=None,
                 height=58, width=120, center=False, fill=theme.CARD):
        super().__init__(parent, height=height, width=width, bg=theme.BG,
                         highlightthickness=0, cursor="hand2" if command else "")
        self.title, self.subtitle, self.color = title, subtitle, color
        self.center, self.fill, self.selected, self.hover = center, fill, False, False
        self.command = command
        self.bind("<Configure>", lambda _: self.draw())
        self.bind("<Button-1>", lambda _: self.command and self.command())
        self.bind("<Enter>", lambda _: self.set_hover(True))
        self.bind("<Leave>", lambda _: self.set_hover(False))

    def set_hover(self, value):
        self.hover = value and bool(self.command)
        self.draw()

    def update_card(self, **kw):
        self.__dict__.update(kw)
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        edge = self.color if (self.selected or self.hover) else self.fill
        rounded(self, 2, 5, w - 2, h - 1, 18, fill="#07050d", outline="")
        rounded(self, 2, 2, w - 3, h - 5, 18, fill=self.fill, outline=edge, width=3)
        if self.center:
            self.create_text(w / 2, h / 2 - 2, text=self.title, fill=theme.TEXT,
                             font=(FONT, 14, "bold"))
            return
        y = h / 2 - 2
        self.create_text(18, y - 11 if self.subtitle else y, text=self.title, anchor="w",
                         fill=self.color, font=(FONT, 12, "bold"))
        if self.subtitle:
            self.create_text(18, y + 12, text=self.subtitle, anchor="w", fill=theme.MUTED,
                             font=(FONT, 10), width=max(100, w - 36))


class App(tk.Frame):
    def __init__(self, root):
        super().__init__(root, bg=theme.BG, padx=18, pady=12)
        self.root = root
        self.events = queue.Queue()
        self.optimizer = None
        self.source = tk.StringVar()
        self.profile = "equilibrado"
        self.zip_output = tk.BooleanVar()

        root.title(f"Funkin Mod Optimizer {__version__}")
        root.configure(bg=theme.BG)
        root.minsize(760, 680)
        self.icon = self.image("icon.png")
        if self.icon:
            root.iconphoto(True, self.icon)
        self.pack(fill="both", expand=True)

        self.banner = self.image("banner.png")
        tk.Label(self, image=self.banner, bg=theme.BG, bd=0).pack()

        row = tk.Frame(self, bg=theme.BG)
        row.pack(fill="x", pady=(8, 4))
        self.source_card = Card(row, "1. TU MOD", "Elige una carpeta o un .zip", theme.PURPLE,
                                width=440)
        self.source_card.selected = True
        self.source_card.pack(side="left", fill="x", expand=True)
        Card(row, "Carpeta", color=theme.CYAN, command=self.pick_folder, center=True,
             width=130).pack(side="left", padx=8)
        Card(row, "ZIP", color=theme.CYAN, command=self.pick_zip, center=True,
             width=90).pack(side="left")

        self.cards = {}
        for key, name, description, color in theme.PROFILE_CARDS:
            card = Card(self, name.upper(), description, color,
                        command=lambda k=key: self.set_profile(k))
            card.pack(fill="x", pady=2)
            self.cards[key] = card
        self.set_profile(self.profile)

        tk.Checkbutton(self, text="Guardar como .zip", variable=self.zip_output, bg=theme.BG,
                       fg=theme.TEXT, selectcolor=theme.CARD, activebackground=theme.BG,
                       activeforeground=theme.TEXT, highlightthickness=0, bd=0,
                       font=(FONT, 10)).pack(anchor="w", pady=4)

        self.start_button = Card(self, "¡OPTIMIZAR!", color=theme.YELLOW, command=self.toggle,
                                 center=True, fill=theme.PINK)
        self.start_button.pack(fill="x", pady=4)
        self.bar = tk.Canvas(self, height=12, bg=theme.CARD, highlightthickness=0)
        self.bar.pack(fill="x", pady=4)
        self.status = tk.Label(self, text="Tu mod original no se modifica.", bg=theme.BG,
                               fg=theme.MUTED, font=(FONT, 10))
        self.status.pack()
        self.score = tk.Label(self, text="", bg=theme.BG, fg=theme.GREEN, font=(FONT, 20, "bold"))
        self.score.pack()
        self.log = tk.Text(self, height=6, wrap="word", state="disabled", bg=theme.CARD,
                           fg=theme.MUTED, bd=0, highlightthickness=0, padx=10, pady=8, font=(FONT, 9))
        self.log.pack(fill="both", expand=True)
        if not ffmpeg.find_ffmpeg():
            self.write("Aviso: no se encontró FFmpeg; audio y video no se optimizarán.")
        self.after(100, self.poll)

    def image(self, name):
        try:
            return tk.PhotoImage(file=os.path.join(ASSETS, name))
        except tk.TclError:
            return None

    def set_profile(self, key):
        if self.optimizer:
            return
        self.profile = key
        for name, card in self.cards.items():
            card.update_card(selected=name == key,
                             fill=theme.CARD_ON if name == key else theme.CARD)

    def set_source(self, path):
        if path:
            self.source.set(path)
            shown = path if len(path) <= 55 else "…" + path[-54:]
            self.source_card.update_card(subtitle=shown)

    def pick_folder(self):
        if not self.optimizer:
            self.set_source(filedialog.askdirectory(title="Carpeta del mod"))

    def pick_zip(self):
        if not self.optimizer:
            self.set_source(filedialog.askopenfilename(title="Mod en zip",
                                                       filetypes=[("ZIP", "*.zip")]))

    def write(self, value):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("end", value)
        self.log.configure(state="disabled")

    def progress(self, fraction):
        self.bar.delete("all")
        self.bar.create_rectangle(0, 0, self.bar.winfo_width() * fraction, 20,
                                  fill=theme.GREEN, width=0)

    def toggle(self):
        if self.optimizer:
            self.optimizer.cancel.set()
            self.status.configure(text="Cancelando…")
            return
        source = self.source.get()
        if not os.path.exists(source):
            messagebox.showwarning("Falta el mod", "Elige una carpeta o un .zip.")
            return
        options = Options(profile=self.profile, zip_output=self.zip_output.get())
        self.optimizer = Optimizer(options, lambda *a: self.events.put(("progress", a)))
        self.start_button.update_card(title="CANCELAR", fill=theme.CARD_ON)
        self.progress(0)
        self.write("")
        self.score.configure(text="")
        self.status.configure(text="Preparando…")

        def work(opt):
            try:
                self.events.put(("done", opt.run(source)))
            except Exception as e:
                self.events.put(("error", f"Error: {e}"))

        threading.Thread(target=work, args=(self.optimizer,), daemon=True).start()

    def finish(self):
        self.optimizer = None
        self.start_button.update_card(title="¡OPTIMIZAR!", fill=theme.PINK)

    def poll(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "progress":
                    done, total, name = data
                    self.progress(done / max(total, 1))
                    self.status.configure(text=f"{done}/{total}  {os.path.basename(name)}")
                elif kind == "error":
                    self.finish()
                    self.status.configure(text="No se pudo optimizar")
                    self.write(data)
                else:
                    self.finish()
                    self.write(data.text())
                    if data.cancelled:
                        self.status.configure(text="Cancelado. No se guardó nada.")
                    else:
                        self.status.configure(text="¡Listo!")
                        self.score.configure(text=f"-{data.saved_percent:.1f}%   "
                                             f"{human(data.before)} → {human(data.after)}")
        except queue.Empty:
            pass
        self.after(100, self.poll)


def main():
    if len(sys.argv) > 1:
        from fnfopt.__main__ import main as cli
        if sys.stdout is None:  # exe sin consola
            sys.stdout = sys.stderr = open(os.devnull, "w")
        sys.exit(cli())
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
