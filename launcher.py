"""Potatoe Launcher 4.1 - nowoczesny launcher Minecrafta (Fabric/Forge/NeoForge/Quilt), tryb offline."""
import io
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
import tkinter as tk
import tkinter.filedialog as fd
import tkinter.messagebox as mb

import customtkinter as ctk
from PIL import Image

import core
import icons
import modrinth
import packs
import skin3d
import updater

try:  # przeciąganie plików myszką (opcjonalne)
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except Exception:  # noqa: BLE001
    HAS_DND = False

ACCENT = "#F28C28"
ACCENT_HOVER = "#C9701A"
GREEN = "#2FB36A"
GREEN_HOVER = "#259256"
RED = "#D8443F"
RED_HOVER = "#B2332F"
BG = "#0A0A0C"
SIDEBAR = "#0F0F12"
CARD = "#151519"
CARD2 = "#1F1F25"
BORDER = "#2E2E36"
SHADOW = "#060608"
TEXT = "#F2F2F5"
MUTED = "#A3A3AE"
DIM = "#7A7A85"

# Własna obsługa kółka myszy (App._on_wheel) - domyślna w customtkinter na Linuksie gubi zdarzenia nad dziećmi ramki
# wlasna obsluga scrolla ponizej
APP_DIR = Path(__file__).resolve().parent

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

POPULAR_SKINS = ["Notch", "jeb_", "Dinnerbone", "Grumm", "Searge", "slicedlime", "Xlson", "kingbdogz"]
SIDE_W = 270


def open_folder(path):
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def fmt_num(n):
    n = int(n or 0)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1000:
        return f"{n / 1000:.0f}k"
    return str(n)


class Tip:
    """Maleńka podpowiedź po najechaniu myszką (dla ikon w pasku bocznym)."""

    def __init__(self, widget, text):
        self.w, self.text, self.tw = widget, text, None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")

    def show(self, _e=None):
        if self.tw:
            return
        self.tw = tk.Toplevel(self.w)
        self.tw.wm_overrideredirect(True)
        self.tw.wm_geometry(f"+{self.w.winfo_rootx() + 62}+{self.w.winfo_rooty() + 12}")
        tk.Label(self.tw, text=self.text, bg="#202024", fg="#FFFFFF", padx=10, pady=5).pack()

    def hide(self, _e=None):
        if self.tw:
            self.tw.destroy()
            self.tw = None


class InstanceDialog(ctk.CTkToplevel):
    """Okno tworzenia / edycji profilu (instancji)."""

    def __init__(self, app, inst=None):
        super().__init__(app)
        self.app, self.inst = app, inst
        self.title("Edytuj profil" if inst else "Nowy profil")
        self.geometry("460x440")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(app)
        self.grid_columnconfigure(0, weight=1)
        box = ctk.CTkFrame(self, fg_color=CARD, corner_radius=18, border_width=1, border_color=BORDER)
        box.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        box.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(box, text="Edytuj profil" if inst else "Nowy profil",
                     font=ctk.CTkFont(size=19, weight="bold")).grid(row=0, column=0, padx=20, pady=(18, 10), sticky="w")
        ctk.CTkLabel(box, text="Nazwa", text_color=MUTED).grid(row=1, column=0, padx=20, sticky="w")
        self.name = ctk.CTkEntry(box, height=40, corner_radius=12, placeholder_text="np. Moja paczka PvP")
        self.name.grid(row=2, column=0, padx=20, pady=(2, 10), sticky="ew")
        ctk.CTkLabel(box, text="Wersja gry", text_color=MUTED).grid(row=3, column=0, padx=20, sticky="w")
        self.version = ctk.CTkOptionMenu(box, values=app.versions, height=40, corner_radius=12, fg_color=CARD2,
                                         button_color=ACCENT, button_hover_color=ACCENT_HOVER,
                                         command=lambda _v: self.check_support())
        self.version.grid(row=4, column=0, padx=20, pady=(2, 10), sticky="ew")
        ctk.CTkLabel(box, text="Loader modów", text_color=MUTED).grid(row=5, column=0, padx=20, sticky="w")
        self.loader = ctk.CTkSegmentedButton(box, values=core.LOADERS, selected_color=ACCENT,
                                             selected_hover_color=ACCENT_HOVER, unselected_color=CARD2,
                                             text_color="#FFFFFF", command=lambda _v: self.check_support())
        self.loader.grid(row=6, column=0, padx=20, pady=(2, 4), sticky="ew")
        self.info = ctk.CTkLabel(box, text="", text_color=MUTED, wraplength=380, justify="left")
        self.info.grid(row=7, column=0, padx=20, pady=(4, 8), sticky="w")
        ctk.CTkButton(box, text="Zapisz" if inst else "Utwórz", height=44, corner_radius=12, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color="#141414", font=ctk.CTkFont(size=15, weight="bold"),
                      command=self.on_save).grid(row=8, column=0, padx=20, pady=(6, 18), sticky="ew")
        if inst:
            self.name.insert(0, inst["name"])
            self.version.set(inst["version"])
            self.loader.set(inst["loader"])
        else:
            self.version.set(core.DEFAULT_VERSION)
            self.loader.set("Fabric")
        self._seq = 0
        self.check_support()
        try:
            self.after(150, self.grab_set)
        except Exception:  # noqa: BLE001
            pass

    def check_support(self):
        self._seq += 1
        seq, loader, version = self._seq, self.loader.get(), self.version.get()
        if loader == "Vanilla":
            self.info.configure(text="Czysta gra bez modów.", text_color=MUTED)
            return
        self.info.configure(text="Sprawdzam, czy ten loader obsługuje tę wersję...", text_color=MUTED)

        def work():
            ok = core.loader_supported(loader, version)
            self.after(0, lambda: self._show_support(seq, loader, version, ok))
        threading.Thread(target=work, daemon=True).start()

    def _show_support(self, seq, loader, version, ok):
        if seq != self._seq or not self.winfo_exists():
            return
        if ok is True:
            self.info.configure(text=f"✓ {loader} obsługuje Minecrafta {version}.", text_color="#4CC38A")
        elif ok is False:
            self.info.configure(text=f"✗ {loader} nie ma wersji dla {version}. Wybierz inną wersję lub loader.", text_color="#FF6B6B")
        else:
            self.info.configure(text="Nie udało się sprawdzić (brak internetu?). Instalacja i tak spróbuje.", text_color=ACCENT)

    def on_save(self):
        name = self.name.get().strip()
        if not name:
            mb.showwarning("Profil", "Podaj nazwę profilu.", parent=self)
            return
        version, loader = self.version.get(), self.loader.get()
        if loader != "Vanilla" and core.loader_supported(loader, version) is False:
            mb.showerror("Profil", f"{loader} nie obsługuje wersji {version}.", parent=self)
            return
        if self.inst:
            changed = (self.inst["version"], self.inst["loader"]) != (version, loader)
            self.inst.update(name=name, version=version, loader=loader)
            if changed:
                self.inst["installed_id"] = ""
            core.save_instance(self.inst)
            iid = self.inst["id"]
        else:
            iid = core.create_instance(name, version, loader)["id"]
            p = self.app.cfg.get("skin_path")
            if self.app.cfg.get("skin_active") and p and os.path.exists(p):
                try:
                    core.apply_skin(p)
                except Exception:  # noqa: BLE001
                    pass
        self.app.cfg["selected"] = iid
        core.save_config(self.app.cfg)
        self.app.refresh_all()
        self.destroy()


_BaseApp = (ctk.CTk, TkinterDnD.DnDWrapper) if HAS_DND else (ctk.CTk,)


class TargetDialog(ctk.CTkToplevel):
    """Okno „Gdzie dodać?”: wybór profili (jeden, wszystkie z daną wersją gry albo wszystkie)."""

    def __init__(self, app, what, on_ok, vanilla_ok=False):
        super().__init__(app)
        self.app, self.on_ok = app, on_ok
        self.items = core.list_instances()
        self.title("Gdzie dodać?")
        self.geometry("500x560")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        box = ctk.CTkFrame(self, fg_color=CARD, corner_radius=18, border_width=1, border_color=BORDER)
        box.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        box.grid_columnconfigure(0, weight=1)
        box.grid_rowconfigure(3, weight=1)
        ctk.CTkLabel(box, text="Gdzie dodać?", text_color=TEXT, font=ctk.CTkFont(size=19, weight="bold")).grid(
            row=0, column=0, padx=20, pady=(18, 0), sticky="w")
        ctk.CTkLabel(box, text=what, text_color=MUTED, wraplength=440, justify="left").grid(
            row=1, column=0, padx=20, pady=(2, 10), sticky="w")
        quick = ctk.CTkFrame(box, fg_color="transparent")
        quick.grid(row=2, column=0, padx=20, sticky="ew")
        cur = app.current
        if cur:
            app.ghost_btn(quick, "Tylko aktualny", lambda: self._pick(lambda i: i["id"] == cur["id"]), height=32).pack(
                side="left", padx=(0, 6))
            app.ghost_btn(quick, f"Wszystkie z {cur['version']}", lambda: self._pick(lambda i: i["version"] == cur["version"]),
                          height=32).pack(side="left", padx=6)
        app.ghost_btn(quick, "Wszystkie", lambda: self._pick(lambda i: True), height=32).pack(side="left", padx=6)
        lst = ctk.CTkScrollableFrame(box, fg_color=CARD2, corner_radius=14)
        lst.grid(row=3, column=0, padx=20, pady=12, sticky="nsew")
        lst.grid_columnconfigure(0, weight=1)
        self.checks = []
        for i, it in enumerate(self.items):
            cb = ctk.CTkCheckBox(lst, text=f"{it['name'][:26]}   •   {it['version']}  {core.loader_label(it)}",
                                 fg_color=ACCENT, hover_color=ACCENT_HOVER, border_color="#55555E",
                                 command=self._count)
            cb.grid(row=i, column=0, sticky="w", padx=10, pady=6)
            if cur and it["id"] == cur["id"]:
                cb.select()
            self.checks.append(cb)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.grid(row=4, column=0, padx=20, pady=(0, 18), sticky="ew")
        row.grid_columnconfigure((0, 1), weight=1, uniform="x")
        app.ghost_btn(row, "Anuluj", self.destroy, height=42).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.ok_btn = ctk.CTkButton(row, text="", height=42, corner_radius=12, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                    text_color="#141414", font=ctk.CTkFont(size=14, weight="bold"), command=self.accept)
        self.ok_btn.grid(row=0, column=1, padx=(6, 0), sticky="ew")
        self._count()
        try:
            self.lift()
            self.attributes("-topmost", True)
            self.after(100, lambda: self.attributes("-topmost", False))
            self.after(100, self.grab_set)
            self.after(150, self.focus_force)
        except Exception:
            pass

    def _pick(self, pred):
        for cb, it in zip(self.checks, self.items):
            cb.select() if pred(it) else cb.deselect()
        self._count()

    def _chosen(self):
        return [it for cb, it in zip(self.checks, self.items) if cb.get()]

    def _count(self):
        n = len(self._chosen())
        self.ok_btn.configure(text=f"Dodaj ({n})", state="normal" if n else "disabled")

    def accept(self):
        chosen = self._chosen()
        self.destroy()
        if chosen:
            self.on_ok(chosen)


class ServerDialog(ctk.CTkToplevel):
    """Dodawanie / edycja ulubionego serwera."""

    def __init__(self, app, idx=None):
        super().__init__(app)
        self.app, self.idx = app, idx
        cur = app.cfg["servers"][idx] if idx is not None else {"name": "", "address": ""}
        self.title("Edytuj serwer" if idx is not None else "Dodaj serwer")
        self.geometry("420x330")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(app)
        self.grid_columnconfigure(0, weight=1)
        box = ctk.CTkFrame(self, fg_color=CARD, corner_radius=18, border_width=1, border_color=BORDER)
        box.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")
        box.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(box, text="Edytuj serwer" if idx is not None else "Dodaj serwer", text_color=TEXT,
                     font=ctk.CTkFont(size=19, weight="bold")).grid(row=0, column=0, padx=20, pady=(18, 12), sticky="w")
        ctk.CTkLabel(box, text="Nazwa", text_color=MUTED).grid(row=1, column=0, padx=20, sticky="w")
        self.name = ctk.CTkEntry(box, height=40, corner_radius=12, placeholder_text="np. Mój serwer")
        self.name.grid(row=2, column=0, padx=20, pady=(2, 12), sticky="ew")
        ctk.CTkLabel(box, text="Adres", text_color=MUTED).grid(row=3, column=0, padx=20, sticky="w")
        self.addr = ctk.CTkEntry(box, height=40, corner_radius=12, placeholder_text="mc.example.com lub mc.example.com:25565")
        self.addr.grid(row=4, column=0, padx=20, pady=(2, 16), sticky="ew")
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.grid(row=5, column=0, padx=20, pady=(0, 18), sticky="ew")
        row.grid_columnconfigure((0, 1), weight=1, uniform="x")
        app.ghost_btn(row, "Anuluj", self.destroy, height=42).grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkButton(row, text="Zapisz" if idx is not None else "Dodaj", height=42, corner_radius=12, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color="#141414", font=ctk.CTkFont(size=14, weight="bold"),
                      command=self.on_save).grid(row=0, column=1, padx=(6, 0), sticky="ew")
        self.name.insert(0, cur["name"])
        self.addr.insert(0, cur["address"])
        self.bind("<Return>", lambda _e: self.on_save())
        try:
            self.after(150, self.grab_set)
        except Exception:  # noqa: BLE001
            pass

    def on_save(self):
        name, addr = self.name.get().strip(), self.addr.get().strip()
        if not addr or " " in addr:
            mb.showwarning("Serwer", "Podaj adres serwera, np. mc.example.com lub mc.example.com:25565.", parent=self)
            return
        self.app.save_server(self.idx, name or addr, addr)
        self.destroy()


class App(*_BaseApp):
    def __init__(self):
        super().__init__(className="potatoe-launcher")
        self._setup_font()
        if HAS_DND:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
            except Exception:  # noqa: BLE001
                pass
        self.title("Potatoe Launcher")
        self._set_window_icon()
        self.geometry("1260x760")
        self.minsize(1100, 680)
        self.configure(fg_color=BG)

        self.cfg = core.load_config()
        core.ensure_default_instance()
        self.versions = core.sort_versions(core.FALLBACK_VERSIONS)
        self._srv_labels, self._srv_cache, self._srv_pending = {}, {}, set()
        self.instances = []
        self.current = None
        self.runs = {}             # id profilu -> {"proc": Popen|None, "phase": "install"|"play"} (można grać w kilka naraz)
        self.update_info = None
        self.progress_max = 1
        self._icons, self._tiles, self._remote_icons = {}, {}, {}
        self._hero_img = self._skin_imgs = None
        self._search_seq = 0
        self._browse_loaded = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self.pages = {
            "Start": self._build_home(),
            "Profile": self._build_profiles(),
            "Mody": self._build_mods(),
            "Skiny": self._build_skins(),
            "Konsola": self._build_console(),
            "Ustawienia": self._build_settings(),
        }
        self.side = self._build_side_panel()
        self.refresh_all()
        self.show("Start")
        threading.Thread(target=self._load_versions, daemon=True).start()
        self._install_scroll()
        self._page_name = "Start"
        self.after(1500, self._ping_servers)
        self.after(2500, lambda: threading.Thread(target=self._check_updates_bg, daemon=True).start())
        self.after(45000, self._ping_tick)

    # ---------- narzędzia ----------

    @property
    def busy(self):
        return bool(self.runs)

    # --- kółko myszy ---

    def _install_scroll(self):
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self.bind_all("<Button-4>", lambda e: self._on_wheel(e, 1), add="+")
        self.bind_all("<Button-5>", lambda e: self._on_wheel(e, -1), add="+")

    def _on_wheel(self, event, direction=None):
        try:
            w = self.winfo_containing(event.x_root, event.y_root)
        except Exception:
            w = getattr(event, "widget", None)
        if direction is None:
            direction = 1 if getattr(event, "delta", 0) > 0 else -1
        cur = w
        while cur is not None:
            canvas = getattr(cur, "_parent_canvas", None) or getattr(cur, "_canvas", None)
            if canvas is not None and hasattr(canvas, "yview_scroll"):
                try:
                    first, last = canvas.yview()
                    if (first, last) != (0.0, 1.0):
                        canvas.yview_scroll(-direction * 3, "units")
                        return "break"
                except Exception:
                    pass
            if cur.__class__.__name__ in ("Canvas", "CTkCanvas", "CTkScrollableFrame"):
                try:
                    cur.yview_scroll(-direction * 3, "units")
                    return "break"
                except Exception:
                    pass
            cur = getattr(cur, "master", None)

    def _setup_font(self):
        """Wybiera najładniejszą dostępną czcionkę systemową."""
        try:
            import tkinter.font as tkfont
            fams = set(tkfont.families(self))
            for f in ("Inter", "Ubuntu", "Segoe UI", "Noto Sans", "Cantarell", "DejaVu Sans"):
                if f in fams:
                    for osn in ("Linux", "Windows", "macOS"):
                        ctk.ThemeManager.theme["CTkFont"][osn]["family"] = f
                    break
        except Exception:  # noqa: BLE001
            pass

    def _set_window_icon(self):
        try:
            self._win_icon = tk.PhotoImage(file=str(core.asset("icons/256x256.png")))
            self.iconphoto(True, self._win_icon)
            # CTk potrafi nadpisać ikonę chwilę po starcie - ustawiamy jeszcze raz
            self.after(300, lambda: self.iconphoto(True, self._win_icon))
        except Exception:  # noqa: BLE001
            pass

    def logo_image(self, size):
        try:
            pil = Image.open(core.asset("logo.png")).convert("RGBA")
            return ctk.CTkImage(light_image=pil, dark_image=pil, size=(size, size))
        except Exception:  # noqa: BLE001
            return self.tile("Potatoe", size)

    def primary_btn(self, parent, text, cmd, icon=None, height=38, width=0):
        return ctk.CTkButton(parent, text=("  " + text) if icon else text, command=cmd, height=height, width=width,
                             image=self.ic(icon, 16, "#201004") if icon else None, compound="left", corner_radius=12,
                             fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#201004",
                             font=ctk.CTkFont(size=13, weight="bold"))

    def empty_state(self, parent, icon, title, sub="", actions=()):
        """Ładny pusty stan: ikona, tytuł, opis i przyciski akcji (zamiast surowego tekstu)."""
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=0, column=0, pady=44)
        badge = ctk.CTkFrame(box, width=68, height=68, corner_radius=34, fg_color="#241A10", border_width=1,
                             border_color="#4A3319")
        badge.pack()
        badge.pack_propagate(False)
        ctk.CTkLabel(badge, text="", image=self.ic(icon, 30, ACCENT)).pack(expand=True)
        ctk.CTkLabel(box, text=title, text_color=TEXT, font=ctk.CTkFont(size=17, weight="bold")).pack(pady=(14, 2))
        if sub:
            ctk.CTkLabel(box, text=sub, text_color=MUTED, wraplength=400, justify="center").pack()
        if actions:
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(pady=(18, 0))
            for text, cmd, primary, icon_name in actions:
                b = (self.primary_btn(row, text, cmd, icon_name, height=40) if primary
                     else self.ghost_btn(row, text, cmd, icon=icon_name, height=40))
                b.pack(side="left", padx=5)
        return box

    def footer(self, parent, row):
        f = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12, border_width=1, border_color=BORDER)
        f.grid(row=row, column=0, sticky="ew", pady=(10, 0))
        f.grid_columnconfigure(1, weight=1)
        left = ctk.CTkLabel(f, text="", text_color=TEXT, font=ctk.CTkFont(size=12, weight="bold"), anchor="w")
        left.grid(row=0, column=0, padx=(14, 8), pady=9, sticky="w")
        right = ctk.CTkLabel(f, text="", text_color=MUTED, font=ctk.CTkFont(size=12), anchor="e")
        right.grid(row=0, column=1, padx=(8, 14), pady=9, sticky="e")
        return left, right

    def ic(self, name, size=20, color="#DDDDDD"):
        key = (name, size, color)
        if key not in self._icons:
            pil = icons.icon(name, size * 3, color)
            self._icons[key] = ctk.CTkImage(light_image=pil, dark_image=pil, size=(size, size))
        return self._icons[key]

    def tile(self, name, size=56):
        key = (name, size)
        if key not in self._tiles:
            pil = icons.tile(name, size * 2, radius=16)
            self._tiles[key] = ctk.CTkImage(light_image=pil, dark_image=pil, size=(size, size))
        return self._tiles[key]

    def ui(self, fn, *a):
        self.after(0, lambda: fn(*a))

    def _load_versions(self):
        versions = core.fetch_versions()
        self.ui(setattr, self, "versions", versions)

    def card(self, parent, **kw):
        kw.setdefault("fg_color", CARD)
        kw.setdefault("corner_radius", 18)
        kw.setdefault("border_width", 1)
        kw.setdefault("border_color", BORDER)
        return ctk.CTkFrame(parent, **kw)

    def ghost_btn(self, parent, text, cmd, icon=None, width=0, danger=False, height=36):
        return ctk.CTkButton(parent, text=text, command=cmd, image=self.ic(icon, 16) if icon else None,
                             compound="left", height=height, corner_radius=12, width=width,
                             fg_color="#3A1C1C" if danger else CARD2, border_width=1,
                             border_color="#5A2A2A" if danger else BORDER,
                             hover_color="#5A2A2A" if danger else "#26262C", text_color="#E8E8E8")

    def get_skin(self):
        """Aktualny skin (wybrany plik albo wbudowany domyślny) jako obraz 64x64."""
        p = self.cfg.get("skin_path")
        if p and os.path.exists(p):
            try:
                return core.load_skin(p)
            except ValueError:
                pass
        return core.default_skin()

    # ---------- pasek boczny (same ikony) ----------

    def _build_sidebar(self):
        side = ctk.CTkFrame(self, width=76, corner_radius=0, fg_color=SIDEBAR)
        side.grid(row=0, column=0, sticky="ns")
        side.grid_propagate(False)
        self.logo_img = self.logo_image(54)
        logo = ctk.CTkLabel(side, text="", image=self.logo_img)
        logo.pack(pady=(16, 14))
        ctk.CTkFrame(side, height=1, width=40, fg_color=BORDER).pack(pady=(0, 12))
        self.nav = {}
        self.nav_wrap = side
        for name, icon, tip in (("Start", "home", "Start"), ("Profile", "profiles", "Profile"),
                                ("Mody", "mods", "Mody"), ("Skiny", "skin", "Skiny"), ("Konsola", "console", "Konsola")):
            self._nav_button(side, name, icon, tip).pack(pady=4)
        self._nav_button(side, "Ustawienia", "settings", "Ustawienia").pack(side="bottom", pady=(4, 18))
        self.run_dot = ctk.CTkLabel(side, text="●", text_color="#2FB36A", font=ctk.CTkFont(size=18))

    def _nav_button(self, parent, name, icon, tip):
        b = ctk.CTkButton(parent, text="", image=self.ic(icon, 24), width=52, height=52, corner_radius=14,
                          fg_color="transparent", hover_color="#1E1E23", command=lambda n=name: self.show(n))
        Tip(b, tip)
        self.nav[name] = (b, icon)
        return b

    def show(self, name):
        for n, f in self.pages.items():
            f.grid_forget()
            b, icon = self.nav[n]
            b.configure(fg_color="transparent", image=self.ic(icon, 24))
        self.pages[name].grid(row=0, column=1, sticky="nsew", padx=24, pady=20)
        b, icon = self.nav[name]
        b.configure(fg_color="#2A1D10", image=self.ic(icon, 24, ACCENT))
        self._page_name = name
        if name == "Mody":
            self.refresh_mods()
        self._place_side(name)

    def _place_side(self, name):
        if self.cfg.get("show_panel", True) and name in ("Start", "Profile"):
            self.side.grid(row=0, column=2, sticky="ns", padx=(0, 18), pady=18)
        else:
            self.side.grid_forget()

    def refresh_all(self):
        self.instances = core.recent_instances()
        ids = [i["id"] for i in self.instances]
        if self.cfg.get("selected") not in ids:
            self.cfg["selected"] = ids[0] if ids else ""
        self.current = next((i for i in self.instances if i["id"] == self.cfg["selected"]), None)
        self.refresh_header()
        self.refresh_home()
        self.refresh_profiles()
        self.refresh_mods()
        self.refresh_side()

    # ---------- Start ----------

    def _build_home(self):
        page = ctk.CTkFrame(self, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(3, weight=1)

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        self.head_icon = ctk.CTkLabel(head, text="", width=40, height=40)
        self.head_icon.pack(side="left", padx=(0, 12))
        self.greet = ctk.CTkLabel(head, text="", text_color=TEXT, font=ctk.CTkFont(size=26, weight="bold"))
        self.greet.pack(side="left")
        self.update_btn = ctk.CTkButton(head, text="", height=36, corner_radius=12, fg_color="#1D3A28",
                                        hover_color="#27503A", border_width=1, border_color=GREEN, text_color="#CFF5DD",
                                        font=ctk.CTkFont(size=13, weight="bold"), command=self._do_update)

        wrap = ctk.CTkFrame(page, fg_color=SHADOW, corner_radius=22, border_width=1, border_color=BORDER)
        wrap.grid(row=1, column=0, sticky="ew")
        wrap.grid_columnconfigure(0, weight=1)
        self.hero_lbl = ctk.CTkLabel(wrap, text="", height=270)
        self.hero_lbl.grid(row=0, column=0, sticky="ew", padx=2, pady=(2, 4))
        pill = ctk.CTkFrame(page, fg_color="#0C0C0E", corner_radius=22, border_width=1, border_color="#3A3A42")
        self.accounts = ctk.CTkComboBox(pill, values=self.cfg["accounts"] or [self.cfg["nick"]], width=250, height=36,
                                        corner_radius=14, fg_color=CARD2, border_color=BORDER, button_color=ACCENT,
                                        button_hover_color=ACCENT_HOVER, dropdown_fg_color=CARD2,
                                        command=lambda _v: self.refresh_header())
        self.accounts.set(self.cfg["nick"])
        ctk.CTkLabel(pill, text="Konto (nick):", text_color=MUTED).pack(side="left", padx=(18, 8), pady=10)
        self.accounts.pack(side="left", padx=(0, 16), pady=10)
        self.accounts.bind("<FocusOut>", lambda _e: self.refresh_header())
        self.accounts.bind("<Return>", lambda _e: self.refresh_header())
        pill.place(in_=self.hero_lbl, relx=0.5, rely=1.0, anchor="s", y=-14)

        row = ctk.CTkFrame(page, fg_color="transparent")
        row.grid(row=2, column=0, sticky="ew", pady=(18, 6))
        ctk.CTkLabel(row, text="", image=self.ic("clock", 18, MUTED)).pack(side="left", padx=(2, 8))
        ctk.CTkLabel(row, text="Ostatnio grane profile", text_color=TEXT,
                     font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")

        self.list = ctk.CTkScrollableFrame(page, fg_color="transparent")
        self.list.grid(row=3, column=0, sticky="nsew")
        self.list.grid_columnconfigure(0, weight=1)

        pc = self.card(page, corner_radius=16)
        pc.grid(row=4, column=0, sticky="ew", pady=(10, 12))
        pc.grid_columnconfigure(0, weight=1)
        self.status = ctk.CTkLabel(pc, text="Gotowy do gry", text_color=TEXT, anchor="w",
                                   font=ctk.CTkFont(size=13, weight="bold"))
        self.status.grid(row=0, column=0, padx=(18, 8), pady=(12, 0), sticky="w")
        self.percent = ctk.CTkLabel(pc, text="", text_color=ACCENT, font=ctk.CTkFont(size=13, weight="bold"))
        self.percent.grid(row=0, column=1, padx=(8, 18), pady=(12, 0), sticky="e")
        self.progress = ctk.CTkProgressBar(pc, progress_color=ACCENT, fg_color="#2A2A31", height=10, corner_radius=5)
        self.progress.set(0)
        self.progress.grid(row=1, column=0, columnspan=2, sticky="ew", padx=18, pady=(8, 14))

        bottom = ctk.CTkFrame(page, fg_color="transparent")
        bottom.grid(row=5, column=0, sticky="ew")
        bottom.grid_columnconfigure((0, 1), weight=1, uniform="b")
        ctk.CTkButton(bottom, text="  Zarządzaj profilami", image=self.ic("profiles", 20, "#201004"), compound="left",
                      height=52, corner_radius=16, fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#201004",
                      font=ctk.CTkFont(size=15, weight="bold"), command=lambda: self.show("Profile")).grid(
            row=0, column=0, padx=(0, 6), sticky="ew")
        ctk.CTkButton(bottom, text="  Dodaj mody", image=self.ic("plus", 18, "#EEEEEE"), compound="left", height=52,
                      corner_radius=16, fg_color=CARD2, hover_color="#2A2A31", border_width=1, border_color=BORDER,
                      text_color=TEXT, font=ctk.CTkFont(size=15, weight="bold"),
                      command=lambda: self.show("Mody")).grid(row=0, column=1, padx=(6, 0), sticky="ew")
        return page

    # --- pasek postępu ---

    def _prog_indeterminate(self):
        self.progress.configure(mode="indeterminate")
        self.percent.configure(text="")
        self.progress.start()

    def _prog_frac(self, frac):
        if self.progress.cget("mode") == "indeterminate":
            self.progress.stop()
            self.progress.configure(mode="determinate")
        frac = max(0.0, min(1.0, frac))
        self.progress.set(frac)
        self.percent.configure(text=f"{int(frac * 100)}%")

    def _prog_reset(self):
        try:
            self.progress.stop()
        except Exception:  # noqa: BLE001
            pass
        self.progress.configure(mode="determinate", progress_color=ACCENT)
        self.progress.set(0)
        self.percent.configure(text="")

    def get_nick(self):
        return self.accounts.get().strip() or self.cfg["nick"]

    def refresh_header(self):
        nick = self.get_nick()
        skin = self.get_skin()
        slim = bool(self.cfg.get("slim"))
        head = core.head_image(skin, 40)
        self._head = ctk.CTkImage(light_image=head, dark_image=head, size=(40, 40))
        self.head_icon.configure(image=self._head)
        self.greet.configure(text=f"Witaj z powrotem, {nick}!")
        key = (self.cfg.get("skin_path"), slim, nick)
        if key != getattr(self, "_hero_key", None):
            pil = icons.hero(skin, slim, "", 780, 270) if "hero" in dir(icons) else skin.resize((780, 270))
            self._hero_img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(780, 270))
            self.hero_lbl.configure(image=self._hero_img)
            self._hero_key = key

    def _ago_line(self, it):
        return f"{core.loader_label(it)} {it['version']}  •  {core.ago(it.get('last_played', 0))}"

    def refresh_home(self):
        for w in self.list.winfo_children():
            w.destroy()
        if not self.instances:
            self.empty_state(self.list, "profiles", "Nie masz jeszcze profili",
                             "Utwórz pierwszy profil, wybierz wersję gry i loader modów.",
                             [("Nowy profil", lambda: InstanceDialog(self), True, "plus")])
            return
        for i, it in enumerate(self.instances):
            self._profile_row(self.list, i, it)

    def _profile_row(self, parent, i, it):
        run = self.runs.get(it["id"])
        running = run is not None
        sel = self.current is not None and self.current["id"] == it["id"]
        wrap = ctk.CTkFrame(parent, fg_color=SHADOW, corner_radius=18)
        wrap.grid(row=i, column=0, sticky="ew", pady=5, padx=(0, 6))
        wrap.grid_columnconfigure(0, weight=1)
        c = ctk.CTkFrame(wrap, fg_color=CARD, corner_radius=16, border_width=1,
                         border_color=GREEN if running else (ACCENT if sel else BORDER))
        c.grid(row=0, column=0, sticky="ew", padx=1, pady=(1, 3))
        c.grid_columnconfigure(1, weight=1)
        img = ctk.CTkLabel(c, text="", image=self.tile(it["name"], 56))
        img.grid(row=0, column=0, rowspan=2, padx=14, pady=12)
        name = ctk.CTkLabel(c, text=it["name"][:30], text_color=TEXT, font=ctk.CTkFont(size=16, weight="bold"), anchor="w")
        name.grid(row=0, column=1, sticky="sw", pady=(12, 0))
        sub = ctk.CTkLabel(c, text=self._ago_line(it), text_color=MUTED, anchor="w")
        sub.grid(row=1, column=1, sticky="nw", pady=(0, 12))
        for w in (c, img, name, sub):
            w.bind("<Button-1>", lambda _e, iid=it["id"]: self.select(iid))

        if running and run.get("proc") is not None:
            btn = ctk.CTkButton(c, text="  Stop", image=self.ic("stop", 16, "#FFFFFF"), compound="left", width=120,
                                height=40, corner_radius=12, fg_color=RED, hover_color=RED_HOVER,
                                font=ctk.CTkFont(size=15, weight="bold"),
                                command=lambda iid=it["id"]: self.kill_game(iid))
        else:
            btn = ctk.CTkButton(c, text="  Graj" if not running else "  Start...", image=self.ic("play", 16, "#FFFFFF"),
                                compound="left", width=120, height=40, corner_radius=12, fg_color=GREEN,
                                hover_color=GREEN_HOVER, font=ctk.CTkFont(size=15, weight="bold"),
                                state="disabled" if running else "normal",
                                command=lambda iid=it["id"]: self.launch(iid))
        btn.grid(row=0, column=2, rowspan=2, padx=8)
        ctk.CTkButton(c, text="", image=self.ic("settings", 18), width=40, height=40, corner_radius=12,
                      fg_color=CARD2, hover_color="#2A2A31", border_width=1, border_color=BORDER,
                      command=lambda x=it: InstanceDialog(self, x)).grid(row=0, column=3, rowspan=2, padx=(0, 16))

    def select(self, iid):
        self.cfg["selected"] = iid
        core.save_config(self.cfg)
        self.refresh_all()

    # ---------- uruchamianie ----------

    def launch(self, iid, server=""):
        if iid in self.runs:
            return
        inst = core.load_instance(iid)
        if not inst:
            return
        nick = self.get_nick()
        if not core.valid_nick(nick):
            mb.showwarning("Nick", "Nick musi mieć 3-16 znaków: litery bez polskich znaków, cyfry lub _.")
            return
        self.cfg["nick"] = nick
        if nick not in self.cfg["accounts"]:
            self.cfg["accounts"].append(nick)
            self.accounts.configure(values=self.cfg["accounts"])
        self.cfg["selected"] = iid
        core.save_config(self.cfg)
        core.touch_played(inst)
        if not self.runs:
            self.log_clear()
        self.runs[iid] = {"proc": None, "phase": "install"}
        self._set_status(f"Przygotowuję grę ({inst['name']})...")
        if not self._installing_other(iid):
            self._prog_reset()
            self._prog_indeterminate()
        self.run_dot.pack(side="bottom", pady=(0, 6))
        self.refresh_all()
        threading.Thread(target=self._play_thread, args=(inst, nick, server), daemon=True).start()

    def _installing_other(self, iid):
        return any(r["phase"] == "install" for k, r in self.runs.items() if k != iid)

    def _play_thread(self, inst, nick, server):
        cfg = dict(self.cfg)
        iid = inst["id"]
        run = self.runs[iid]
        tag = f"[{inst['name']}] "

        def log(t):
            self.ui(self.append_log, (tag if len(self.runs) > 1 else "") + t)

        callback = {
            "setStatus": lambda t: self.ui(self._set_status, t),
            "setProgress": lambda v: self.ui(self._prog_frac, v / max(self.progress_max, 1)),
            "setMax": lambda m: setattr(self, "progress_max", m),
        }
        try:
            self.ui(self._set_status, f"{inst['name']}: sprawdzam pliki gry (pierwszy raz potrwa kilka minut)...")
            version_id = core.install(inst, callback, cfg)
            java = core.resolve_java(inst, cfg, callback)
            if java:
                cfg["java"] = java
                log(f"Java: {java}\n")
            if cfg.get("auto_deps", True) and inst["loader"] != "Vanilla":
                self.ui(self._set_status, f"{inst['name']}: sprawdzam zależności modów...")
                try:
                    got, missing = modrinth.ensure_dependencies(core.mods_dir(iid), inst["version"], inst["loader"],
                                                                lambda t: log(t + "\n"))
                    if got:
                        log("Dociągnięto biblioteki: " + ", ".join(got) + "\n")
                    if missing:
                        log("Nie znaleziono na Modrinth zależności: " + ", ".join(missing) + "\n")
                except Exception as e:  # noqa: BLE001
                    log(f"Pominięto sprawdzanie zależności: {e}\n")
            cmd = core.build_command(inst, version_id, nick, cfg, server)
            env, _jvm = core.game_env(cfg)
            if not self._installing_other(iid):
                self.ui(self._prog_frac, 1.0)
                self.ui(lambda: self.progress.configure(progress_color=GREEN))
            self.ui(self._set_status, f"Gra działa jako {nick} ({inst['name']}, {version_id}).")
            log(f"--- start: {inst['name']} / {version_id} ---\n")
            proc = core.start_game(cmd, core.game_dir(iid), env)
            run["proc"], run["phase"] = proc, "play"
            self.ui(self.refresh_all)
            for line in proc.stdout:
                log(line)
            code = proc.wait()
            self.ui(self._set_status, f"{inst['name']}: gra zamknięta (kod {code}).")
        except Exception as e:  # noqa: BLE001
            if not self._installing_other(iid):
                self.ui(self._prog_reset)
            self.ui(self._set_status, f"Błąd ({inst['name']}): {e}")
            log(f"BŁĄD: {e!r}\n")
        finally:
            self.ui(self._done, iid)

    def _set_status(self, t):
        self.status.configure(text=t)
        self.console_status.configure(text=t)

    def _done(self, iid):
        self.runs.pop(iid, None)
        if not self.runs:
            self.run_dot.pack_forget()
        if not any(r["phase"] == "install" for r in self.runs.values()):
            self._prog_reset()
            if self.runs:
                self.progress.configure(progress_color=GREEN)
        self.refresh_all()

    def kill_game(self, iid=None):
        """Zamyka grę wskazanego profilu; bez argumentu (przycisk w Konsoli) - wszystkie uruchomione."""
        targets = [iid] if iid else list(self.runs)
        for i in targets:
            proc = (self.runs.get(i) or {}).get("proc")
            if proc and proc.poll() is None:
                proc.terminate()

    # ---------- Profile ----------

    def _build_profiles(self):
        page = ctk.CTkFrame(self, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(page, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        ctk.CTkLabel(top, text="Profile", font=ctk.CTkFont(size=26, weight="bold")).pack(side="left")
        ctk.CTkButton(top, text="  Nowy profil", image=self.ic("plus", 16, "#201004"), compound="left", height=40,
                      corner_radius=12, fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#201004",
                      font=ctk.CTkFont(size=14, weight="bold"), command=lambda: InstanceDialog(self)).pack(side="right")
        self.prof_list = ctk.CTkScrollableFrame(page, fg_color="transparent")
        self.prof_list.grid(row=1, column=0, sticky="nsew")
        self.prof_list.grid_columnconfigure(0, weight=1)
        return page

    def refresh_profiles(self):
        for w in self.prof_list.winfo_children():
            w.destroy()
        for i, it in enumerate(core.list_instances()):
            n_mods = len([m for m in core.list_mods(it["id"]) if m["enabled"]])
            c = ctk.CTkFrame(self.prof_list, fg_color=CARD, corner_radius=16, border_width=1, border_color=BORDER)
            c.grid(row=i, column=0, sticky="ew", pady=5, padx=(0, 6))
            c.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(c, text="", image=self.tile(it["name"], 64)).grid(row=0, column=0, rowspan=2, padx=14, pady=12)
            ctk.CTkLabel(c, text=it["name"], font=ctk.CTkFont(size=17, weight="bold"), anchor="w").grid(
                row=0, column=1, sticky="sw", pady=(12, 0))
            ctk.CTkLabel(c, text=f"Minecraft {it['version']}  •  {core.loader_label(it)}  •  {n_mods} modów",
                         text_color=MUTED, anchor="w").grid(row=1, column=1, sticky="nw", pady=(0, 12))
            row = ctk.CTkFrame(c, fg_color="transparent")
            row.grid(row=0, column=2, rowspan=2, padx=12)
            self.ghost_btn(row, "Edytuj", lambda x=it: InstanceDialog(self, x)).pack(side="left", padx=3)
            self.ghost_btn(row, "Folder", lambda x=it: open_folder(core.game_dir(x["id"])), icon="folder").pack(side="left", padx=3)
            self.ghost_btn(row, "Napraw", lambda x=it: self.repair(x)).pack(side="left", padx=3)
            self.ghost_btn(row, "Usuń", lambda x=it: self.delete_instance(x), danger=True).pack(side="left", padx=3)

    def repair(self, it):
        if mb.askyesno("Napraw", "Przy następnym starcie gra i loader zostaną zainstalowane od nowa. Kontynuować?"):
            it["installed_id"] = ""
            core.save_instance(it)

    def delete_instance(self, it):
        if it["id"] in self.runs:
            mb.showinfo("Profil", "Najpierw zamknij grę.")
            return
        if mb.askyesno("Usuń profil", f"Usunąć „{it['name']}” razem z modami i światami?\nTego nie można cofnąć."):
            core.delete_instance(it["id"])
            self.refresh_all()

    # ---------- Mody ----------

    def _build_mods(self):
        page = ctk.CTkFrame(self, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(page, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        top.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(top, text="Mody", text_color=TEXT, font=ctk.CTkFont(size=26, weight="bold")).grid(
            row=0, column=0, sticky="w")
        self.mods_count = ctk.CTkLabel(top, text="", text_color=MUTED)
        self.mods_count.grid(row=1, column=0, sticky="w")
        pick = ctk.CTkFrame(top, fg_color="transparent")
        pick.grid(row=0, column=2, rowspan=2, sticky="e")
        ctk.CTkLabel(pick, text="Profil:", text_color=MUTED).pack(side="left", padx=(0, 8))
        self.mod_inst = ctk.CTkOptionMenu(pick, values=["-"], width=210, height=38, corner_radius=12, fg_color=CARD2,
                                          button_color=ACCENT, button_hover_color=ACCENT_HOVER,
                                          command=self._mod_inst_chosen)
        self.mod_inst.pack(side="left")

        self.mod_tabs = ctk.CTkSegmentedButton(page, values=["Zainstalowane", "Shadery i zasoby", "Przeglądaj Modrinth"],
                                               height=38, selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
                                               unselected_color=CARD2, text_color="#FFFFFF",
                                               command=self._mod_tab)
        self.mod_tabs.set("Zainstalowane")
        self.mod_tabs.grid(row=1, column=0, sticky="w", pady=(14, 12))

        # --- zainstalowane ---
        self.inst_view = ctk.CTkFrame(page, fg_color="transparent")
        self.inst_view.grid(row=2, column=0, sticky="nsew")
        self.inst_view.grid_columnconfigure(0, weight=1)
        self.inst_view.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(self.inst_view, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.primary_btn(bar, "Dodaj pliki (.jar, .mrpack)", self.add_files_dialog, "plus").pack(side="left", padx=(0, 8))
        self.mods_update_btn = self.ghost_btn(bar, "Aktualizuj mody", self.update_mods, icon="refresh", height=38)
        self.mods_update_btn.pack(side="left", padx=(0, 8))
        self.ghost_btn(bar, "Przeglądaj Modrinth", self._go_browse, icon="search", height=38).pack(side="left", padx=(0, 8))
        self.ghost_btn(bar, "Folder modów", lambda: self.current and open_folder(core.mods_dir(self.current["id"])),
                       icon="folder", height=38).pack(side="left")
        self.search = ctk.StringVar()
        self.search.trace_add("write", lambda *_: self.refresh_mods())
        ctk.CTkEntry(bar, textvariable=self.search, placeholder_text="Szukaj wśród zainstalowanych...", width=220,
                     height=38, corner_radius=12).pack(side="right")
        self.mod_list = ctk.CTkScrollableFrame(self.inst_view, fg_color=CARD, corner_radius=18, border_width=1,
                                               border_color=BORDER)
        self.mod_list.grid(row=1, column=0, sticky="nsew")
        self.mod_list.grid_columnconfigure(0, weight=1)
        self.mod_stats, hint = self.footer(self.inst_view, 2)
        hint.configure(text=("Przeciągnij pliki na okno, aby je dodać  •  " if HAS_DND else "") +
                       "zmiany działają od następnego startu gry")

        # --- shadery i paczki zasobów ---
        self.packs_view = ctk.CTkFrame(page, fg_color="transparent")
        self.packs_view.grid_columnconfigure(0, weight=1)
        self.packs_view.grid_rowconfigure(1, weight=1)
        pbar = ctk.CTkFrame(self.packs_view, fg_color="transparent")
        pbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.primary_btn(pbar, "Dodaj plik (.zip, .mrpack)", self.add_files_dialog, "plus").pack(side="left", padx=(0, 8))
        self.ghost_btn(pbar, "Folder shaderów", lambda: self.current and open_folder(packs.pack_dir(self.current["id"], "shader")),
                       icon="folder", height=38).pack(side="left", padx=(0, 8))
        self.ghost_btn(pbar, "Folder zasobów", lambda: self.current and open_folder(packs.pack_dir(self.current["id"], "resourcepack")),
                       icon="folder", height=38).pack(side="left")
        self.packs_list = ctk.CTkScrollableFrame(self.packs_view, fg_color=CARD, corner_radius=18, border_width=1,
                                                 border_color=BORDER)
        self.packs_list.grid(row=1, column=0, sticky="nsew")
        self.packs_list.grid_columnconfigure(0, weight=1)
        self.packs_stats, phint = self.footer(self.packs_view, 2)
        phint.configure(text="Shadery działają z modem Iris (Fabric/Quilt) lub OptiFine")

        # --- Modrinth ---
        self.browse_view = ctk.CTkFrame(page, fg_color="transparent")
        self.browse_view.grid_columnconfigure(0, weight=1)
        self.browse_view.grid_rowconfigure(2, weight=1)
        sbar = ctk.CTkFrame(self.browse_view, fg_color="transparent")
        sbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        sbar.grid_columnconfigure(0, weight=1)
        self.q = ctk.CTkEntry(sbar, placeholder_text="Szukaj na Modrinth (puste = najpopularniejsze)...",
                              height=38, corner_radius=12)
        self.q.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.q.bind("<Return>", lambda _e: self.search_modrinth())
        self.primary_btn(sbar, "Szukaj", self.search_modrinth, "search").grid(row=0, column=1)
        opts = ctk.CTkFrame(self.browse_view, fg_color="transparent")
        opts.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.b_type = ctk.CTkSegmentedButton(opts, values=list(modrinth.PROJECT_TYPES), height=34, selected_color=CARD2,
                                             selected_hover_color="#2A2A31", unselected_color=CARD, text_color=TEXT,
                                             command=lambda _v: self.search_modrinth())
        self.b_type.set("Mody")
        self.b_type.pack(side="left")
        self.b_sort = ctk.CTkOptionMenu(opts, values=list(modrinth.SORTS), width=190, height=34, corner_radius=10,
                                        fg_color=CARD2, button_color=CARD2, button_hover_color="#2A2A31",
                                        command=lambda _v: self.search_modrinth())
        self.b_sort.set("Popularność")
        self.b_sort.pack(side="right")
        self.b_strict = ctk.CTkSwitch(opts, text="Tylko zgodne z profilem", progress_color=ACCENT,
                                      command=self.search_modrinth)
        self.b_strict.select()
        self.b_strict.pack(side="right", padx=(0, 16))
        self.browse_list = ctk.CTkScrollableFrame(self.browse_view, fg_color=CARD, corner_radius=18, border_width=1,
                                                  border_color=BORDER)
        self.browse_list.grid(row=2, column=0, sticky="nsew")
        self.browse_list.grid_columnconfigure(0, weight=1)
        self.browse_left, self.browse_info = self.footer(self.browse_view, 3)
        self._b = {"offset": 0, "total": 0, "rows": 0, "more": None}

        if HAS_DND:
            for w in (page, self.mod_list, getattr(self.mod_list, "_parent_canvas", None)):
                if w is None:
                    continue
                try:
                    w.drop_target_register(DND_FILES)
                    w.dnd_bind("<<Drop>>", self._on_drop)
                except Exception:  # noqa: BLE001
                    pass
        return page

    def _go_browse(self):
        self.mod_tabs.set("Przeglądaj Modrinth")
        self._mod_tab("Przeglądaj Modrinth")

    def _mod_inst_chosen(self, name):
        for it in self.instances:
            if it["name"] == name:
                self.select(it["id"])
                self._browse_loaded = None
                if self.mod_tabs.get() == "Przeglądaj Modrinth":
                    self.search_modrinth()
                return

    def _mod_tab(self, tab):
        for v in (self.inst_view, self.packs_view, self.browse_view):
            v.grid_forget()
        if tab == "Zainstalowane":
            self.inst_view.grid(row=2, column=0, sticky="nsew")
        elif tab == "Shadery i zasoby":
            self.packs_view.grid(row=2, column=0, sticky="nsew")
            self.refresh_packs()
        else:
            self.browse_view.grid(row=2, column=0, sticky="nsew")
            key = (self.current["id"], self.current["version"], self.current["loader"]) if self.current else None
            if key != self._browse_loaded:
                self.search_modrinth()

    # --- dodawanie plików: .jar, .mrpack, shadery i paczki zasobów (.zip) ---

    def _on_drop(self, event):
        try:
            files = self.tk.splitlist(event.data)
        except Exception:  # noqa: BLE001
            files = [event.data]
        self.add_files(list(files))
        return event.action

    def add_files_dialog(self):
        if not self.current:
            mb.showinfo("Mody", "Najpierw utwórz profil.")
            return
        self.add_files(list(fd.askopenfilenames(title="Wybierz pliki", filetypes=[
            ("Mody i paczki", "*.jar *.zip *.mrpack"), ("Wszystkie pliki", "*.*")])))

    def add_files(self, paths):
        if not paths:
            return
        low = lambda p: p.lower()  # noqa: E731
        jars = [p for p in paths if low(p).endswith(".jar")]
        mrpacks = [p for p in paths if low(p).endswith(".mrpack")]
        zips = [p for p in paths if low(p).endswith(".zip")]
        other = [p for p in paths if p not in jars + mrpacks + zips]
        if other:
            mb.showinfo("Pliki", "Obsługiwane są pliki .jar (mody), .mrpack (paczki modów) i .zip (shadery, paczki zasobów).")
        if mrpacks:
            self._import_mrpacks(mrpacks)
        shaders, resources = [], []
        for z in zips:
            kind = packs.classify_zip(z)
            if kind == "unknown":
                ans = mb.askyesnocancel("Rodzaj paczki", f"Nie rozpoznaję rodzaju pliku:\n{os.path.basename(z)}\n\n"
                                        "Tak = shader, Nie = paczka zasobów, Anuluj = pomiń.")
                if ans is None:
                    continue
                kind = "shader" if ans else "resourcepack"
            (shaders if kind == "shader" else resources).append(z)
        if jars:
            TargetDialog(self, f"Mody: {', '.join(os.path.basename(p) for p in jars)[:120]}",
                         lambda t, j=jars: self._copy_mods(j, t))
        if shaders:
            TargetDialog(self, f"Shadery: {', '.join(os.path.basename(p) for p in shaders)[:120]}",
                         lambda t, j=shaders: self._copy_packs(j, t, "shader"))
        if resources:
            TargetDialog(self, f"Paczki zasobów: {', '.join(os.path.basename(p) for p in resources)[:120]}",
                         lambda t, j=resources: self._copy_packs(j, t, "resourcepack"))

    def _copy_mods(self, jars, targets):
        for t in targets:
            for p in jars:
                try:
                    core.add_mod(t["id"], p)
                except OSError as e:
                    mb.showerror("Mody", str(e))
        self.refresh_all()
        self._resolve_deps(targets)

    def _copy_packs(self, files, targets, kind):
        for t in targets:
            for p in files:
                try:
                    packs.add_pack(t["id"], p, kind)
                except OSError as e:
                    mb.showerror("Paczki", str(e))
        self.refresh_all()
        self.refresh_packs()

    def _resolve_deps(self, targets):
        """Po dodaniu modów: dociąga brakujące biblioteki (Fabric API, Architectury...) z Modrinth."""
        targets = [t for t in targets if modrinth.supported(t["loader"])]
        if not targets:
            return
        self.mod_stats.configure(text="Sprawdzam zależności dodanych modów...")

        def work():
            got, missing = [], []
            for t in targets:
                try:
                    g, m = modrinth.ensure_dependencies(core.mods_dir(t["id"]), t["version"], t["loader"])
                    got += g
                    missing += m
                except Exception:  # noqa: BLE001
                    pass
            self.ui(self._deps_done, got, sorted(set(missing)))
        threading.Thread(target=work, daemon=True).start()

    def _deps_done(self, got, missing):
        self.refresh_all()
        if got:
            mb.showinfo("Zależności", "Dociągnięto brakujące biblioteki:\n" + "\n".join(sorted(set(got))))
        if missing:
            self.mod_stats.configure(text="Brak na Modrinth: " + ", ".join(missing)[:90])

    def _import_mrpacks(self, paths):
        def work():
            for p in paths:
                try:
                    def prog(done, total, name):
                        msg = f"Importuję {os.path.basename(p)}: {done}/{total}"
                        self.ui(lambda m=msg: self.mod_stats.configure(text=m))
                    inst = packs.import_mrpack(p, prog)
                    self.ui(self._mrpack_done, inst)
                except Exception as e:  # noqa: BLE001
                    self.ui(mb.showerror, "Paczka .mrpack", f"{os.path.basename(p)}: {e}")
        self.mod_stats.configure(text="Importuję paczkę modów...")
        threading.Thread(target=work, daemon=True).start()

    def _mrpack_done(self, inst):
        self.select(inst["id"])
        mb.showinfo("Paczka modów", f"Utworzono profil „{inst['name']}” ({inst['version']}, {inst['loader']}).\n"
                    "Przy pierwszym starcie zainstaluję grę i loader.")

    # --- aktualizacja modów ---

    def update_mods(self):
        inst = self.current
        if not inst or not modrinth.supported(inst["loader"]):
            mb.showinfo("Mody", "Aktualizacje modów działają dla profili Fabric, Quilt, Forge i NeoForge.")
            return
        self.mods_update_btn.configure(state="disabled", text="  Sprawdzam...")
        self.mod_stats.configure(text="Sprawdzam aktualizacje na Modrinth...")

        def work():
            try:
                ups = modrinth.check_updates(core.mods_dir(inst["id"]), inst["version"], inst["loader"])
                names = []
                if ups:
                    self.ui(lambda: self.mods_update_btn.configure(text=f"  Aktualizuję ({len(ups)})..."))
                    names = modrinth.apply_updates(core.mods_dir(inst["id"]), ups, core.backup_dir(inst["id"]))
                    modrinth.ensure_dependencies(core.mods_dir(inst["id"]), inst["version"], inst["loader"])
                self.ui(self._mods_updated, names, None)
            except Exception as e:  # noqa: BLE001
                self.ui(self._mods_updated, [], str(e))
        threading.Thread(target=work, daemon=True).start()

    def _mods_updated(self, names, err):
        self.mods_update_btn.configure(state="normal", text="  Aktualizuj mody")
        self.refresh_all()
        if err:
            self.mod_stats.configure(text="Nie udało się sprawdzić aktualizacji (brak internetu?)")
        elif names:
            self.mod_stats.configure(text=f"Zaktualizowano mody: {len(names)} (stare wersje w kopii zapasowej)")
            mb.showinfo("Aktualizacja modów", "Zaktualizowano:\n" + "\n".join(names[:15]) +
                        "\n\nStare pliki są w folderze mods-backup profilu.")
        else:
            self.mod_stats.configure(text="Wszystkie mody są aktualne ✓")
        self.after(7000, self.refresh_mods)

    def refresh_mods(self):
        names = [i["name"] for i in self.instances] or ["-"]
        self.mod_inst.configure(values=names)
        if self.current:
            self.mod_inst.set(self.current["name"])
        for w in self.mod_list.winfo_children():
            w.destroy()
        if not self.current:
            self.mods_count.configure(text="")
            self.mod_stats.configure(text="")
            self.empty_state(self.mod_list, "profiles", "Najpierw utwórz profil",
                             "Mody są przypisane do profilu (wersja gry + loader).",
                             [("Nowy profil", lambda: InstanceDialog(self), True, "plus")])
            return
        mods = core.list_mods(self.current["id"])
        on = sum(1 for m in mods if m["enabled"])
        self.mods_count.configure(text=f"{self.current['version']}  •  {core.loader_label(self.current)}")
        self.mod_stats.configure(text=f"Zainstalowane: {len(mods)}   •   Włączone: {on}   •   Wyłączone: {len(mods) - on}")
        q = self.search.get().strip().lower()
        shown = [m for m in mods if q in m["name"].lower() or q in m["file"].lower()]
        if not shown:
            if q:
                self.empty_state(self.mod_list, "search", "Brak pasujących modów",
                                 f"Nic nie pasuje do „{self.search.get().strip()[:40]}”.",
                                 [("Wyczyść wyszukiwanie", lambda: self.search.set(""), False, None)])
            else:
                self.empty_state(self.mod_list, "mods", "Ten profil nie ma jeszcze modów",
                                 "Dodaj własne pliki .jar albo pobierz mody prosto z Modrinth.",
                                 [("Dodaj pliki", self.add_files_dialog, True, "plus"),
                                  ("Przeglądaj Modrinth", self._go_browse, False, "search")])
            return
        for i, m in enumerate(shown):
            row = ctk.CTkFrame(self.mod_list, fg_color=CARD2, corner_radius=14)
            row.grid(row=i, column=0, sticky="ew", padx=4, pady=3)
            row.grid_columnconfigure(1, weight=1)
            state = {"file": m["file"]}
            sw = ctk.CTkSwitch(row, text="", width=46, progress_color=GREEN)
            if m["enabled"]:
                sw.select()
            sw.configure(command=lambda s=state, w=sw: self.toggle_mod(s, w))
            sw.grid(row=0, column=0, rowspan=2, padx=(14, 4), pady=10)
            title = m["name"] + (f"  {m['version']}" if m["version"] else "")
            ctk.CTkLabel(row, text=title[:70], text_color=TEXT, font=ctk.CTkFont(size=14, weight="bold"), anchor="w").grid(
                row=0, column=1, sticky="w", padx=8, pady=(8, 0))
            ctk.CTkLabel(row, text=(m["desc"][:90] if m["desc"] else m["file"]), text_color=MUTED, anchor="w").grid(
                row=1, column=1, sticky="w", padx=8, pady=(0, 8))
            self.ghost_btn(row, "Usuń", lambda s=state: self.delete_mod(s), icon="trash", danger=True, width=80,
                           height=34).grid(row=0, column=2, rowspan=2, padx=14)

    def refresh_packs(self):
        for w in self.packs_list.winfo_children():
            w.destroy()
        if not self.current:
            self.packs_stats.configure(text="")
            self.empty_state(self.packs_list, "profiles", "Najpierw utwórz profil", "")
            return
        items = packs.list_packs(self.current["id"])
        n_s = sum(1 for i in items if i["kind"] == "shader")
        self.packs_stats.configure(text=f"Shadery: {n_s}   •   Paczki zasobów: {len(items) - n_s}")
        if not items:
            self.empty_state(self.packs_list, "skin", "Brak shaderów i paczek zasobów",
                             "Dodaj plik .zip albo pobierz paczkę z Modrinth.",
                             [("Dodaj plik", self.add_files_dialog, True, "plus"),
                              ("Przeglądaj Modrinth", self._go_browse, False, "search")])
            return
        for i, it in enumerate(items):
            row = ctk.CTkFrame(self.packs_list, fg_color=CARD2, corner_radius=14)
            row.grid(row=i, column=0, sticky="ew", padx=4, pady=3)
            row.grid_columnconfigure(1, weight=1)
            chip = "Shader" if it["kind"] == "shader" else "Zasoby"
            ctk.CTkLabel(row, text=chip, width=64, height=26, corner_radius=8, text_color="#201004" if it["kind"] == "shader" else TEXT,
                         fg_color=ACCENT if it["kind"] == "shader" else "#33333B",
                         font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, padx=14, pady=14)
            ctk.CTkLabel(row, text=it["file"][:80], text_color=TEXT, anchor="w",
                         font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=1, sticky="w", padx=4)
            ctk.CTkLabel(row, text=f"{it['size'] / 1_048_576:.1f} MB" if it["size"] else "folder", text_color=MUTED).grid(
                row=0, column=2, padx=10)
            self.ghost_btn(row, "Usuń", lambda x=it: self._del_pack(x), icon="trash", danger=True, width=80, height=34).grid(
                row=0, column=3, padx=14)

    def _del_pack(self, it):
        if mb.askyesno("Usuń", f"Usunąć {it['file']}?"):
            packs.remove_pack(self.current["id"], it["kind"], it["file"])
            self.refresh_packs()

    def toggle_mod(self, state, sw):
        try:
            state["file"] = core.set_mod_enabled(self.current["id"], state["file"], bool(sw.get()))
        except OSError as e:
            mb.showerror("Mody", str(e))

    def delete_mod(self, state):
        if mb.askyesno("Usuń mod", f"Usunąć {state['file']}?"):
            core.remove_mod(self.current["id"], state["file"])
            self.refresh_all()

    # --- Modrinth ---

    def _clear_browse(self):
        for w in self.browse_list.winfo_children():
            w.destroy()
        self._b.update(rows=0, more=None)

    def search_modrinth(self, append=False):
        inst = self.current
        ptype = modrinth.PROJECT_TYPES[self.b_type.get()]
        strict = bool(self.b_strict.get())
        if not append:
            self._clear_browse()
            self._b["offset"] = 0
        elif self._b["more"] is not None:
            self._b["more"].configure(state="disabled", text="Ładuję...")
        if not inst:
            self.browse_left.configure(text="")
            self.browse_info.configure(text="")
            self.empty_state(self.browse_list, "profiles", "Najpierw utwórz profil", "",
                             [("Nowy profil", lambda: InstanceDialog(self), True, "plus")])
            return
        if strict and ptype == "mod" and not modrinth.supported(inst["loader"]):
            self.browse_left.configure(text="")
            self.browse_info.configure(text="")
            self.empty_state(self.browse_list, "mods", "Profil Vanilla nie obsługuje modów",
                             "Wybierz loader (Fabric, Forge, NeoForge, Quilt) albo wyłącz filtr „Tylko zgodne z profilem”, "
                             "żeby zobaczyć wszystkie mody z Modrinth.",
                             [("Zmień loader profilu", lambda: InstanceDialog(self, self.current), True, "settings")])
            return
        self._browse_loaded = (inst["id"], inst["version"], inst["loader"])
        self._search_seq += 1
        seq, query = self._search_seq, self.q.get().strip()
        sort = self.b_sort.get()
        index = "relevance" if (query and sort == "Popularność") else modrinth.SORTS[sort]
        offset = self._b["offset"]
        if not append:
            self.empty_state(self.browse_list, "search", "Szukam na Modrinth…", "")
            self.browse_left.configure(text="Wyszukiwanie…")
        scope = f"Minecraft {inst['version']} • {inst['loader']}" if strict else "wszystkie wersje i loadery"
        self.browse_info.configure(text=f"{scope}  •  dane: modrinth.com")

        def work():
            try:
                hits, total = modrinth.search(query, inst["version"], inst["loader"], 20, offset, ptype, index, strict)
                self.ui(self._show_hits, seq, inst, hits, total, ptype, append)
            except Exception as e:  # noqa: BLE001
                self.ui(self._browse_error, seq, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _browse_error(self, seq, msg):
        if seq != self._search_seq:
            return
        self._clear_browse()
        self.browse_left.configure(text="Brak połączenia")
        self.empty_state(self.browse_list, "refresh", "Nie udało się połączyć z Modrinth",
                         "Sprawdź połączenie z internetem i spróbuj ponownie.",
                         [("Spróbuj ponownie", self.search_modrinth, True, "refresh")])

    def _show_hits(self, seq, inst, hits, total, ptype, append):
        if seq != self._search_seq:
            return
        if self._b["more"] is not None:
            self._b["more"].destroy()
            self._b["more"] = None
        if not append:
            self._clear_browse()
        if not hits and not append:
            self.browse_left.configure(text="0 wyników")
            self.empty_state(self.browse_list, "search", "Nic nie znaleziono",
                             "Spróbuj innej frazy albo wyłącz filtr „Tylko zgodne z profilem”.",
                             [("Pokaż popularne", lambda: (self.q.delete(0, "end"), self.search_modrinth()), False, None)])
            return
        label = {"mod": "Zainstaluj", "shader": "Pobierz", "resourcepack": "Pobierz", "modpack": "Importuj"}[ptype]
        for h in hits:
            i = self._b["rows"]
            self._b["rows"] += 1
            row = ctk.CTkFrame(self.browse_list, fg_color=CARD2, corner_radius=14)
            row.grid(row=i, column=0, sticky="ew", padx=4, pady=3)
            row.grid_columnconfigure(1, weight=1)
            icon = ctk.CTkLabel(row, text="", width=48, height=48, image=self.tile(h["title"], 48))
            icon.grid(row=0, column=0, rowspan=2, padx=12, pady=10)
            if h.get("icon_url"):
                threading.Thread(target=self._load_icon, args=(h["icon_url"], icon), daemon=True).start()
            ctk.CTkLabel(row, text=h["title"], text_color=TEXT, font=ctk.CTkFont(size=15, weight="bold"), anchor="w").grid(
                row=0, column=1, sticky="sw", pady=(10, 0))
            by = f"{h['author']}  •  " if h.get("author") else ""
            ctk.CTkLabel(row, text=f"{by}{h.get('description', '')[:100]}", text_color=MUTED, anchor="w").grid(
                row=1, column=1, sticky="nw", pady=(0, 10))
            ctk.CTkLabel(row, text=f"↓ {fmt_num(h.get('downloads'))}", text_color=MUTED).grid(row=0, column=2, rowspan=2, padx=10)
            btn = ctk.CTkButton(row, text=label, width=120, height=36, corner_radius=12, fg_color=GREEN,
                                hover_color=GREEN_HOVER, font=ctk.CTkFont(size=13, weight="bold"))
            btn.configure(command=lambda b=btn, hh=h: self.install_hit(b, hh, ptype))
            btn.grid(row=0, column=3, rowspan=2, padx=(0, 14))
        self._b["offset"] += len(hits)
        self._b["total"] = total
        self.browse_left.configure(text=f"Wyniki: {min(self._b['offset'], total)} z {fmt_num(total) if total > 9999 else total}")
        if self._b["offset"] < total:
            more = self.ghost_btn(self.browse_list, f"Pokaż więcej ({min(20, total - self._b['offset'])})",
                                  lambda: self.search_modrinth(append=True), icon="download", height=40)
            more.grid(row=self._b["rows"], column=0, pady=12)
            self._b["more"] = more

    def _load_icon(self, url, label):
        try:
            if url not in self._remote_icons:
                img = Image.open(io.BytesIO(core.net.get_bytes(url, 15))).convert("RGBA").resize((96, 96))
                self._remote_icons[url] = ctk.CTkImage(light_image=img, dark_image=img, size=(48, 48))
            self.ui(lambda: label.configure(image=self._remote_icons[url]))
        except Exception:  # noqa: BLE001
            pass

    def install_hit(self, btn, h, ptype):
        label = btn.cget("text")
        if ptype == "modpack":
            if not mb.askyesno("Paczka modów", f"Zaimportować „{h['title']}” jako nowy profil?\n"
                               "Pobiorę wszystkie mody z paczki (może to chwilę potrwać)."):
                return
            btn.configure(state="disabled", text="Importuję...")
            threading.Thread(target=self._modpack_work, args=(btn, h, label), daemon=True).start()
            return
        noun = {"mod": "Mod", "shader": "Shader", "resourcepack": "Paczka zasobów"}[ptype]

        def go(targets):
            btn.configure(state="disabled", text="Instaluję...")
            threading.Thread(target=self._install_work, args=(btn, h["project_id"], ptype, targets, label), daemon=True).start()
        TargetDialog(self, f"{noun}: {h['title']}", go)

    def _install_work(self, btn, pid, ptype, targets, label):
        results = []
        for t in targets:
            try:
                if ptype == "mod":
                    if not modrinth.supported(t["loader"]):
                        raise RuntimeError("profil Vanilla nie obsługuje modów")
                    files = modrinth.install(pid, t["version"], t["loader"], core.mods_dir(t["id"]))
                else:
                    kind = "shader" if ptype == "shader" else "resourcepack"
                    files = [modrinth.install_file(pid, ptype, t["version"], t["loader"], packs.pack_dir(t["id"], kind))]
                results.append((t["name"], True, files))
            except Exception as e:  # noqa: BLE001
                results.append((t["name"], False, str(e)))
        self.ui(self._installed_multi, btn, results, label)

    def _installed_multi(self, btn, results, label):
        ok = [r for r in results if r[1]]
        bad = [r for r in results if not r[1]]
        if ok:
            btn.configure(text="Zainstalowano ✓", fg_color=CARD, state="disabled")
        else:
            btn.configure(text=label, state="normal")
        if bad:
            mb.showwarning("Modrinth", "Nie udało się dla:\n" + "\n".join(f"{n}: {m[:90]}" for n, _o, m in bad))
        self.refresh_all()
        self.refresh_packs()

    def _modpack_work(self, btn, h, label):
        import tempfile
        try:
            v = modrinth.best_version(h["project_id"], "", "", "modpack")
            if not v:
                raise RuntimeError("Ta paczka nie ma żadnej wersji.")
            f = modrinth._primary_file(v)
            tmp = Path(tempfile.mkdtemp()) / f["filename"]
            modrinth._download_verified(f, tmp)
            inst = packs.import_mrpack(tmp)
            self.ui(self._mrpack_done, inst)
            self.ui(lambda: btn.configure(text="Zaimportowano ✓", fg_color=CARD, state="disabled"))
        except Exception as e:  # noqa: BLE001
            self.ui(mb.showerror, "Paczka modów", str(e))
            self.ui(lambda: btn.configure(text=label, state="normal"))

    # ---------- Skiny ----------

    def _build_skins(self):
        page = ctk.CTkScrollableFrame(self, fg_color="transparent")
        page.grid_columnconfigure(1, weight=1)
        self.sk_yaw, self.sk_pitch = 0.55, 0.15
        self._sk_last = self._sk_job = self._sk_preview = self._nick_job = None
        self._spin_on = False
        ctk.CTkLabel(page, text="Skiny", font=ctk.CTkFont(size=26, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w")
        ctk.CTkLabel(page, text="W grze offline skin widzisz tylko Ty. Działa we wszystkich profilach.",
                     text_color=MUTED).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 10))

        prev = self.card(page)
        prev.grid(row=2, column=0, sticky="n", padx=(0, 14))
        self.skin_big = ctk.CTkLabel(prev, text="", cursor="fleur")
        self.skin_big.pack(padx=14, pady=(14, 2))
        self.skin_big.bind("<ButtonPress-1>", self._sk_press)
        self.skin_big.bind("<B1-Motion>", self._sk_drag)
        self.skin_big.bind("<Double-Button-1>", lambda _e: self._sk_turn(0.55))
        ctk.CTkLabel(prev, text="Przeciągnij myszką, aby obrócić", text_color=DIM,
                     font=ctk.CTkFont(size=11)).pack(pady=(0, 6))
        vrow = ctk.CTkFrame(prev, fg_color="transparent")
        vrow.pack(pady=(0, 6))
        for text, yaw in (("Przód", 0.0), ("Bok", 1.57), ("Tył", 3.14)):
            self.ghost_btn(vrow, text, lambda y=yaw: self._sk_turn(y), height=30, width=70).pack(side="left", padx=3)
        self.spin = ctk.CTkSwitch(prev, text="Obracaj automatycznie", progress_color=ACCENT, command=self._spin_toggle)
        self.spin.pack(pady=(2, 6))
        self.slim = ctk.CTkSwitch(prev, text="Wąskie ręce (Alex)", progress_color=ACCENT, command=self._skin_slim)
        if self.cfg["slim"]:
            self.slim.select()
        self.slim.pack(pady=(0, 14))

        ctl = self.card(page)
        ctl.grid(row=2, column=1, sticky="new")
        ctl.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(ctl, text="Twój skin", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, padx=18, pady=(16, 6), sticky="w")
        b1 = ctk.CTkFrame(ctl, fg_color="transparent")
        b1.grid(row=1, column=0, padx=18, sticky="w")
        self.ghost_btn(b1, "Wybierz plik PNG", self.pick_skin, icon="folder").pack(side="left", padx=(0, 8))
        ctk.CTkButton(b1, text="Zastosuj w grze", height=36, corner_radius=12, fg_color=GREEN, hover_color=GREEN_HOVER,
                      command=self.apply_skin).pack(side="left", padx=4)
        self.ghost_btn(b1, "Usuń skin", self.remove_skin, danger=True).pack(side="left", padx=8)

        ctk.CTkLabel(ctl, text="Wpisz nick gracza premium - pokażę podgląd 3D, „Pobierz” ustawia ten skin", text_color=MUTED).grid(row=2, column=0, padx=18, pady=(16, 4), sticky="w")
        b2 = ctk.CTkFrame(ctl, fg_color="transparent")
        b2.grid(row=3, column=0, padx=18, sticky="w")
        self.skin_nick = ctk.CTkEntry(b2, width=220, height=36, corner_radius=12, placeholder_text="np. jeb_")
        self.skin_nick.pack(side="left", padx=(0, 8))
        self.skin_nick.bind("<Return>", lambda _e: self.download_skin())
        self.skin_nick.bind("<KeyRelease>", self._nick_typed)
        ctk.CTkButton(b2, text="  Pobierz", image=self.ic("download", 16, "#201004"), compound="left", height=36,
                      corner_radius=12, fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#201004",
                      command=self.download_skin).pack(side="left")
        self.skin_info = ctk.CTkLabel(ctl, text="", text_color=MUTED, wraplength=520, justify="left")
        self.skin_info.grid(row=4, column=0, padx=18, pady=(12, 16), sticky="w")

        ctk.CTkLabel(page, text="Galeria popularnych skinów", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(18, 6))
        self.gallery = ctk.CTkFrame(page, fg_color="transparent")
        self.gallery.grid(row=4, column=0, columnspan=2, sticky="ew")
        self._gallery_imgs = []
        self.refresh_skin_preview()
        self.after(500, self._fix_skins_scroll)
        threading.Thread(target=self._load_gallery, daemon=True).start()
        return page

    def refresh_skin_preview(self):
        self._sk_draw()

    def _sk_source(self):
        skin = self._sk_preview if self._sk_preview is not None else self.get_skin()
        return skin, bool(self.slim.get())

    def _sk_draw(self):
        self._sk_job = None
        skin, slim = self._sk_source()
        pil = skin3d.render(skin, slim, self.sk_yaw, self.sk_pitch, 280, 380)
        self._skin_imgs = ctk.CTkImage(light_image=pil, dark_image=pil, size=(280, 380))
        self.skin_big.configure(image=self._skin_imgs)

    def _sk_schedule(self):
        if self._sk_job is None:
            self._sk_job = self.after(16, self._sk_draw)

    def _sk_press(self, e):
        self._sk_last = (e.x, e.y)

    def _sk_drag(self, e):
        if not self._sk_last:
            return
        dx, dy = e.x - self._sk_last[0], e.y - self._sk_last[1]
        self._sk_last = (e.x, e.y)
        self.sk_yaw += dx * 0.012
        self.sk_pitch = max(-0.6, min(0.6, self.sk_pitch + dy * 0.008))
        self._sk_schedule()

    def _sk_turn(self, yaw):
        self.sk_yaw, self.sk_pitch = yaw, 0.15
        self._sk_schedule()

    def _spin_toggle(self):
        if self.spin.get() and not self._spin_on:
            self._spin_on = True
            self._spin_step()

    def _spin_step(self):
        if not self.spin.get():
            self._spin_on = False
            return
        if self._page_name == "Skiny" and self._sk_last is None:
            self.sk_yaw += 0.06
            self._sk_draw()
        self.after(60, self._spin_step)

    def _nick_typed(self, e=None):
        if e is not None and e.keysym in ("Return", "Tab"):
            return
        if self._nick_job:
            try:
                self.after_cancel(self._nick_job)
            except Exception:  # noqa: BLE001
                pass
        name = self.skin_nick.get().strip()
        if not core.valid_nick(name):
            return
        self._nick_job = self.after(700, lambda n=name: threading.Thread(target=self._preview_nick, args=(n,), daemon=True).start())

    def _preview_nick(self, name):
        try:
            path, slim = core.fetch_skin_by_name(name)
            skin = core.load_skin(str(path))
            self.ui(self._show_nick_preview, name, skin, slim)
        except ValueError as e:
            msg = str(e)
            self.ui(lambda: self.skin_nick.get().strip() == name and self.skin_info.configure(text=msg))

    def _show_nick_preview(self, name, skin, slim):
        if self.skin_nick.get().strip() != name:
            return
        self._sk_preview = skin
        self.slim.select() if slim else self.slim.deselect()
        self._sk_draw()
        self.skin_info.configure(text=f"Podgląd skina gracza {name}. Kliknij „Pobierz”, aby go ustawić.")

    def _use_skin(self, path, slim=None):
        try:
            core.load_skin(str(path))
        except ValueError as e:
            mb.showerror("Skin", str(e))
            return False
        self.cfg["skin_path"] = str(path)
        if slim is not None:
            self.cfg["slim"] = slim
            self.slim.select() if slim else self.slim.deselect()
        core.save_config(self.cfg)
        self._hero_key = None
        self._sk_preview = None
        self.refresh_skin_preview()
        self.refresh_header()
        self.skin_info.configure(text=os.path.basename(str(path)) + " - kliknij „Zastosuj w grze”.")
        return True

    def _skin_slim(self):
        if self._sk_preview is None:   # zmiana dotyczy ustawionego skina, nie tylko podglądu nicku
            self.cfg["slim"] = bool(self.slim.get())
            core.save_config(self.cfg)
            self._hero_key = None
            self.refresh_header()
        self._sk_draw()

    def pick_skin(self):
        p = fd.askopenfilename(title="Wybierz skin", filetypes=[("Obrazy PNG", "*.png")])
        if p:
            self._use_skin(p)

    def download_skin(self):
        name = self.skin_nick.get().strip()
        self.skin_info.configure(text=f"Pobieram skin gracza {name}...")

        def work():
            try:
                path, slim = core.fetch_skin_by_name(name)
                self.ui(lambda: self._use_skin(path, slim))
            except ValueError as e:
                msg = str(e)
                self.ui(lambda: self.skin_info.configure(text=msg))
        threading.Thread(target=work, daemon=True).start()

    def _load_gallery(self):
        for i, nick in enumerate(POPULAR_SKINS):
            cached = core.skins_dir() / f"{nick}.png"
            try:
                if not cached.exists():
                    core.fetch_skin_by_name(nick)
                self.ui(self._gallery_item, i, nick, cached)
            except Exception:  # noqa: BLE001
                continue

    def _gallery_item(self, i, nick, path):
        try:
            skin = core.load_skin(str(path))
        except ValueError:
            return
        pv = core.render_preview(skin, False, False, scale=5)
        img = ctk.CTkImage(light_image=pv, dark_image=pv, size=(pv.width, pv.height))
        self._gallery_imgs.append(img)
        c = ctk.CTkFrame(self.gallery, fg_color=CARD, corner_radius=14, border_width=1, border_color=BORDER)
        c.grid(row=i // 6, column=i % 6, padx=5, pady=5)
        lab = ctk.CTkLabel(c, text="", image=img)
        lab.pack(padx=14, pady=(10, 2))
        nm = ctk.CTkLabel(c, text=nick, text_color=MUTED)
        nm.pack(pady=(0, 8))
        for w in (c, lab, nm):
            w.bind("<Button-1>", lambda _e, p=path: self._use_skin(p))

    def apply_skin(self):
        p = self.cfg.get("skin_path")
        if not p or not os.path.exists(p):
            mb.showinfo("Skin", "Najpierw wybierz plik skina albo pobierz go po nicku.")
            return
        try:
            core.apply_skin(p)
            self.cfg["skin_active"] = True
            core.save_config(self.cfg)
            self.skin_info.configure(text="Skin zastosowany we wszystkich profilach - zobaczysz go po następnym starcie gry.")
        except Exception as e:  # noqa: BLE001
            mb.showerror("Skin", str(e))

    def remove_skin(self):
        core.remove_skin()
        self.cfg["skin_active"] = False
        core.save_config(self.cfg)
        self.skin_info.configure(text="Skin usunięty z gry.")

    # ---------- Konsola ----------

    def _build_console(self):
        page = ctk.CTkFrame(self, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=1)
        top = ctk.CTkFrame(page, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(top, text="Konsola / Logi", font=ctk.CTkFont(size=26, weight="bold")).pack(anchor="w")
        self.console_status = ctk.CTkLabel(top, text="Gra nie jest uruchomiona.", text_color=MUTED)
        self.console_status.pack(anchor="w")
        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", pady=(10, 8))
        self.ghost_btn(bar, "Kopiuj", self.log_copy).pack(side="left", padx=(0, 6))
        self.ghost_btn(bar, "Wyczyść", self.log_clear).pack(side="left", padx=6)
        self.ghost_btn(bar, "Zatrzymaj grę", self.kill_game, danger=True).pack(side="left", padx=6)
        self.log = ctk.CTkTextbox(page, fg_color=CARD, corner_radius=18, border_width=1, border_color=BORDER,
                                  font=ctk.CTkFont(family="monospace", size=12))
        self.log.grid(row=2, column=0, sticky="nsew")
        self.log.configure(state="disabled")
        return page

    def append_log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text)
        try:
            if int(self.log.index("end-1c").split(".")[0]) > 6000:
                self.log.delete("1.0", "1000.0")
        except Exception:  # noqa: BLE001
            pass
        self.log.see("end")
        self.log.configure(state="disabled")

    def log_clear(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def log_copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.log.get("1.0", "end"))

    # ---------- Ustawienia ----------

    def _build_settings(self):
        page = ctk.CTkScrollableFrame(self, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(page, text="Ustawienia", font=ctk.CTkFont(size=26, weight="bold")).grid(row=0, column=0, sticky="w")

        c1 = self.card(page)
        c1.grid(row=1, column=0, sticky="ew", pady=(12, 8))
        c1.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(c1, text="Pamięć RAM", font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=0, padx=18, pady=(14, 0), sticky="w")
        self.ram = ctk.CTkSlider(c1, from_=1, to=32, number_of_steps=31, progress_color=ACCENT, button_color=ACCENT,
                                 button_hover_color=ACCENT_HOVER, command=self._ram_changed)
        self.ram.set(self.cfg["ram"])
        self.ram.grid(row=1, column=0, padx=18, pady=(8, 14), sticky="ew")
        self.ram_label = ctk.CTkLabel(c1, text="", width=70)
        self.ram_label.grid(row=1, column=1, padx=(0, 18))
        self._ram_changed(self.cfg["ram"])

        c2 = self.card(page)
        c2.grid(row=2, column=0, sticky="ew", pady=8)
        c2.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(c2, text="Java", text_color=TEXT, font=ctk.CTkFont(size=15, weight="bold")).grid(
            row=0, column=0, columnspan=2, padx=18, pady=(14, 0), sticky="w")
        ctk.CTkLabel(c2, text="Launcher sam pobiera Javę Eclipse Temurin (Adoptium) do własnego folderu - "
                     "osobno dla Javy 8, 17 i 21, zależnie od wersji gry.", text_color=MUTED, wraplength=760,
                     justify="left").grid(row=1, column=0, columnspan=2, padx=18, pady=(2, 8), sticky="w")
        self.java_src = ctk.CTkSegmentedButton(c2, values=["Temurin (automatycznie)", "Java z gry"], height=34,
                                               selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
                                               unselected_color=CARD2, text_color="#FFFFFF")
        self.java_src.set("Temurin (automatycznie)" if self.cfg.get("java_source", "temurin") == "temurin" else "Java z gry")
        self.java_src.grid(row=2, column=0, padx=18, pady=(0, 8), sticky="w")
        jrow = ctk.CTkFrame(c2, fg_color="transparent")
        jrow.grid(row=3, column=0, columnspan=2, padx=18, sticky="w")
        for m in (8, 17, 21):
            self.ghost_btn(jrow, f"Zainstaluj Javę {m}", lambda mm=m: self.install_java(mm), icon="download", height=34).pack(
                side="left", padx=(0, 8))
        self.java_info = ctk.CTkLabel(c2, text=self._java_installed_text(), text_color=MUTED, anchor="w")
        self.java_info.grid(row=4, column=0, columnspan=2, padx=18, pady=(6, 4), sticky="w")
        ctk.CTkLabel(c2, text="Własna Java (zastępuje powyższe):", text_color=MUTED).grid(
            row=5, column=0, columnspan=2, padx=18, sticky="w")
        self.java = ctk.CTkEntry(c2, height=36, corner_radius=12, placeholder_text="Ścieżka do pliku java / javaw.exe")
        self.java.insert(0, self.cfg["java"])
        self.java.grid(row=6, column=0, padx=(18, 8), pady=(4, 14), sticky="ew")
        row = ctk.CTkFrame(c2, fg_color="transparent")
        row.grid(row=6, column=1, padx=(0, 18))
        self.ghost_btn(row, "Wybierz", self.pick_java).pack(side="left", padx=2)
        self.ghost_btn(row, "Auto", lambda: self.java.delete(0, "end")).pack(side="left", padx=2)

        c3 = self.card(page)
        c3.grid(row=3, column=0, sticky="ew", pady=8)
        ctk.CTkLabel(c3, text="Rozdzielczość okna gry", font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=0, columnspan=4, padx=18, pady=(14, 0), sticky="w")
        ctk.CTkLabel(c3, text="Puste = domyślna.", text_color=MUTED).grid(row=1, column=0, columnspan=4, padx=18, sticky="w")
        self.width = ctk.CTkEntry(c3, width=110, height=36, corner_radius=12, placeholder_text="szerokość")
        self.height_e = ctk.CTkEntry(c3, width=110, height=36, corner_radius=12, placeholder_text="wysokość")
        if self.cfg["width"]:
            self.width.insert(0, str(self.cfg["width"]))
        if self.cfg["height"]:
            self.height_e.insert(0, str(self.cfg["height"]))
        self.width.grid(row=2, column=0, padx=(18, 6), pady=(6, 14))
        ctk.CTkLabel(c3, text="x").grid(row=2, column=1)
        self.height_e.grid(row=2, column=2, padx=6, pady=(6, 14))

        c4 = self.card(page)
        c4.grid(row=4, column=0, sticky="ew", pady=8)
        c4.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(c4, text="Dodatkowe argumenty JVM", font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=0, padx=18, pady=(14, 0), sticky="w")
        self.jvm = ctk.CTkEntry(c4, height=36, corner_radius=12, placeholder_text="np. -XX:+UseG1GC -XX:MaxGCPauseMillis=50")
        self.jvm.insert(0, self.cfg["jvm_args"])
        self.jvm.grid(row=1, column=0, padx=18, pady=(6, 14), sticky="ew")

        row_i = 5
        if not sys.platform.startswith("win"):
            cg = self.card(page)
            cg.grid(row=row_i, column=0, sticky="ew", pady=8)
            cg.grid_columnconfigure(0, weight=1)
            row_i += 1
            ctk.CTkLabel(cg, text="Grafika i zmienne środowiskowe (Linux)", text_color=TEXT,
                         font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=0, padx=18, pady=(14, 0), sticky="w")
            ctk.CTkLabel(cg, text=f"Wykryta sesja: {core.session_type()}", text_color=MUTED).grid(
                row=1, column=0, padx=18, sticky="w")
            self.gfx_labels = {v: k for k, v in core.GFX_SESSIONS.items()}
            self.gfx = ctk.CTkSegmentedButton(cg, values=list(core.GFX_SESSIONS.values()), height=34, selected_color=ACCENT,
                                              selected_hover_color=ACCENT_HOVER, unselected_color=CARD2,
                                              text_color="#FFFFFF")
            self.gfx.set(core.GFX_SESSIONS.get(self.cfg.get("gfx_session", "auto"), core.GFX_SESSIONS["auto"]))
            self.gfx.grid(row=2, column=0, padx=18, pady=(8, 2), sticky="w")
            lib = core.wayland_glfw_lib()
            ctk.CTkLabel(cg, text=("Wayland natywnie: znaleziono " + lib + " (musi pochodzić z libglfw3-wayland)") if lib else
                         "Wayland natywnie wymaga pakietu libglfw3-wayland - bez niego użyj X11 (XWayland) lub Automatycznie.",
                         text_color=DIM, wraplength=760, justify="left", font=ctk.CTkFont(size=11)).grid(
                row=3, column=0, padx=18, pady=(0, 8), sticky="w")
            self.env_checks = {}
            on = set(self.cfg.get("env_flags") or [])
            for i, (key, label, _v) in enumerate(core.ENV_FLAGS):
                cb = ctk.CTkCheckBox(cg, text=label, fg_color=ACCENT, hover_color=ACCENT_HOVER, border_color="#55555E")
                if key in on:
                    cb.select()
                cb.grid(row=4 + i, column=0, padx=18, pady=3, sticky="w")
                self.env_checks[key] = cb
            self.env_custom = ctk.CTkEntry(cg, height=36, corner_radius=12,
                                           placeholder_text="Własne zmienne, np. MESA_GL_VERSION_OVERRIDE=4.6 vblank_mode=0")
            self.env_custom.insert(0, self.cfg.get("env_custom", ""))
            self.env_custom.grid(row=4 + len(core.ENV_FLAGS), column=0, padx=18, pady=(8, 14), sticky="ew")

        cu = self.card(page)
        cu.grid(row=row_i, column=0, sticky="ew", pady=8)
        cu.grid_columnconfigure(0, weight=1)
        row_i += 1
        ctk.CTkLabel(cu, text="Mody i aktualizacje", text_color=TEXT, font=ctk.CTkFont(size=15, weight="bold")).grid(
            row=0, column=0, columnspan=2, padx=18, pady=(14, 6), sticky="w")
        self.deps_sw = ctk.CTkSwitch(cu, text="Przed startem dociągaj brakujące biblioteki modów (Fabric API, Architectury...)",
                                     progress_color=ACCENT)
        if self.cfg.get("auto_deps", True):
            self.deps_sw.select()
        self.deps_sw.grid(row=1, column=0, columnspan=2, padx=18, pady=4, sticky="w")
        self.upd_sw = ctk.CTkSwitch(cu, text="Sprawdzaj aktualizacje launchera przy starcie (GitHub Releases)",
                                    progress_color=ACCENT)
        if self.cfg.get("auto_update", True):
            self.upd_sw.select()
        self.upd_sw.grid(row=2, column=0, columnspan=2, padx=18, pady=4, sticky="w")
        self.upd_repo = ctk.CTkEntry(cu, height=36, corner_radius=12, placeholder_text="wlasciciel/repozytorium (GitHub)")
        self.upd_repo.insert(0, self.cfg.get("update_repo", ""))
        self.upd_repo.grid(row=3, column=0, padx=(18, 8), pady=(6, 6), sticky="ew")
        self.ghost_btn(cu, "Sprawdź teraz", self._manual_update_check, icon="refresh", height=36).grid(
            row=3, column=1, padx=(0, 18))
        ctk.CTkLabel(cu, text=f"Wersja {core.APP_VERSION}   •   dane: {core.data_dir()}", text_color=DIM,
                     font=ctk.CTkFont(size=11)).grid(row=4, column=0, columnspan=2, padx=18, pady=(2, 14), sticky="w")

        c5 = self.card(page)
        c5.grid(row=row_i, column=0, sticky="ew", pady=8)
        row_i += 1
        self.panel_sw = ctk.CTkSwitch(c5, text="Pokaż panel po prawej (skróty i ulubione serwery)", progress_color=ACCENT)
        if self.cfg.get("show_panel", True):
            self.panel_sw.select()
        self.panel_sw.grid(row=0, column=0, padx=18, pady=16, sticky="w")

        btns = ctk.CTkFrame(page, fg_color="transparent")
        btns.grid(row=row_i, column=0, sticky="w", pady=(8, 20))
        ctk.CTkButton(btns, text="Zapisz ustawienia", height=42, corner_radius=12, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color="#201004", font=ctk.CTkFont(size=14, weight="bold"),
                      command=self.save_settings).pack(side="left", padx=(0, 8))
        self.ghost_btn(btns, "Folder launchera", lambda: open_folder(core.data_dir()), icon="folder", height=42).pack(side="left", padx=4)
        self.settings_info = ctk.CTkLabel(btns, text="", text_color="#4CC38A")
        self.settings_info.pack(side="left", padx=10)
        return page

    def _java_installed_text(self):
        import javainst
        have = [str(m) for m in (8, 17, 21) if javainst.java_exe(core.java_root(), m)]
        return "Zainstalowane w launcherze: " + (", ".join("Java " + m for m in have) if have else "jeszcze żadna "
                                                 "(pobiorą się same przy pierwszym starcie gry)")

    def install_java(self, major):
        import javainst
        state = {"max": 0}

        def say(t):
            self.ui(lambda: self.java_info.configure(text=t))

        def setmax(m):
            state["max"] = m

        def setprog(v):
            if state["max"]:
                say(f"Pobieram Javę {major}... {int(v * 100 / state['max'])}%")
        say(f"Pobieram Javę {major}...")

        def work():
            try:
                javainst.ensure(major, core.java_root(), {"setStatus": say, "setMax": setmax, "setProgress": setprog})
                self.ui(lambda: self.java_info.configure(text=self._java_installed_text()))
            except Exception as e:  # noqa: BLE001
                msg = f"Nie udało się zainstalować Javy {major}: {e}"
                self.ui(lambda: self.java_info.configure(text=msg[:140]))
        threading.Thread(target=work, daemon=True).start()

    def _manual_update_check(self):
        self.cfg["update_repo"] = self.upd_repo.get().strip()
        core.save_config(self.cfg)
        threading.Thread(target=self._check_updates_bg, args=(True,), daemon=True).start()

    def _ram_changed(self, v):
        self.ram_label.configure(text=f"{int(round(float(v)))} GB")

    def pick_java(self):
        p = fd.askopenfilename(title="Wybierz plik java")
        if p:
            self.java.delete(0, "end")
            self.java.insert(0, p)

    def save_settings(self):
        def num(entry):
            t = entry.get().strip()
            if not t:
                return 0
            if not t.isdigit():
                raise ValueError("Rozdzielczość musi być liczbą.")
            return int(t)
        try:
            w, h = num(self.width), num(self.height_e)
        except ValueError as e:
            mb.showwarning("Ustawienia", str(e))
            return
        if (w and not h) or (h and not w):
            mb.showwarning("Ustawienia", "Podaj obie wartości rozdzielczości albo żadną.")
            return
        self.cfg.update(ram=int(round(self.ram.get())), java=self.java.get().strip(), width=w, height=h,
                        jvm_args=self.jvm.get().strip(), show_panel=bool(self.panel_sw.get()),
                        java_source="temurin" if self.java_src.get().startswith("Temurin") else "mojang",
                        auto_deps=bool(self.deps_sw.get()), auto_update=bool(self.upd_sw.get()),
                        update_repo=self.upd_repo.get().strip())
        if hasattr(self, "gfx"):
            self.cfg.update(gfx_session=self.gfx_labels.get(self.gfx.get(), "auto"),
                            env_flags=[k for k, cb in self.env_checks.items() if cb.get()],
                            env_custom=self.env_custom.get().strip())
        core.save_config(self.cfg)
        self.settings_info.configure(text="Zapisano.")
        self.after(2500, lambda: self.settings_info.configure(text=""))

    # ---------- panel po prawej: skróty i ulubione serwery ----------

    def _build_side_panel(self):
        p = ctk.CTkFrame(self, width=SIDE_W, fg_color=CARD, corner_radius=18, border_width=1, border_color=BORDER)
        p.grid_propagate(False)
        p.grid_columnconfigure(0, weight=1)
        p.grid_rowconfigure(3, weight=1)
        ctk.CTkLabel(p, text="  Szybkie skróty", image=self.ic("play", 16, ACCENT), compound="left", text_color=TEXT,
                     font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")
        self.quick = ctk.CTkFrame(p, fg_color="transparent")
        self.quick.grid(row=1, column=0, padx=16, sticky="ew")
        self.quick.grid_columnconfigure(0, weight=1)
        hdr = ctk.CTkFrame(p, fg_color="transparent")
        hdr.grid(row=2, column=0, padx=16, pady=(18, 8), sticky="ew")
        hdr.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(hdr, text="  Ulubione serwery", image=self.ic("star", 16, ACCENT), compound="left", text_color=TEXT,
                     font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=0, sticky="w")
        rb = ctk.CTkButton(hdr, text="", image=self.ic("refresh", 14, "#DDDDDD"), width=28, height=28, corner_radius=9,
                           fg_color="transparent", hover_color="#2A2A31",
                           command=lambda: self._ping_servers(force=True))
        rb.grid(row=0, column=1)
        Tip(rb, "Odśwież status serwerów")
        self.srv_list = ctk.CTkScrollableFrame(p, fg_color="transparent")
        self.srv_list.grid(row=3, column=0, padx=10, sticky="nsew")
        self.srv_list.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(p, text="  Dodaj serwer", image=self.ic("plus", 16, "#EEEEEE"), compound="left", height=38,
                      corner_radius=12, fg_color=CARD2, hover_color="#2A2A31", border_width=1, border_color=BORDER,
                      text_color=TEXT, command=lambda: ServerDialog(self)).grid(row=4, column=0, padx=16, pady=(8, 8),
                                                                                  sticky="ew")
        ctk.CTkLabel(p, text="Tryb offline: dołączysz tylko do serwerów\nbez weryfikacji konta (online-mode=false).",
                     text_color=DIM, font=ctk.CTkFont(size=10), justify="left").grid(row=5, column=0, padx=16,
                                                                                    pady=(0, 14), sticky="w")
        return p

    def refresh_side(self):
        for w in self.quick.winfo_children():
            w.destroy()
        for i, it in enumerate(self.instances[:3]):
            b = ctk.CTkButton(self.quick, text=f"  {it['name'][:20]}", image=self.tile(it["name"], 28), compound="left",
                              anchor="w", height=40, corner_radius=12, fg_color=CARD2, hover_color="#2A2A31",
                              border_width=1, border_color=BORDER, text_color=TEXT,
                              state="disabled" if it["id"] in self.runs else "normal",
                              command=lambda iid=it["id"]: self.launch(iid))
            b.grid(row=i, column=0, sticky="ew", pady=3)
        for w in self.srv_list.winfo_children():
            w.destroy()
        self._srv_labels = {}
        servers = self.cfg.get("servers", [])
        if not servers:
            self.empty_state(self.srv_list, "star", "Brak serwerów", "Dodaj swój ulubiony serwer przyciskiem poniżej.")
        for i, s in enumerate(servers):
            r = ctk.CTkFrame(self.srv_list, fg_color=CARD2, corner_radius=14, border_width=1, border_color=BORDER)
            r.grid(row=i, column=0, sticky="ew", pady=4, padx=2)
            r.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(r, text=s["name"][:24], text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold"),
                         anchor="w").grid(row=0, column=0, sticky="w", padx=12, pady=(10, 0))
            ctk.CTkLabel(r, text=s["address"][:30], text_color=MUTED, anchor="w",
                         font=ctk.CTkFont(size=11)).grid(row=1, column=0, sticky="w", padx=12, pady=(0, 0))
            st = ctk.CTkLabel(r, text="", anchor="w", font=ctk.CTkFont(size=11, weight="bold"))
            st.grid(row=2, column=0, sticky="w", padx=12, pady=(2, 0))
            self._srv_labels.setdefault(s["address"], []).append(st)
            self._paint_status(s["address"])
            btns = ctk.CTkFrame(r, fg_color="transparent")
            btns.grid(row=3, column=0, sticky="ew", padx=12, pady=(8, 12))
            btns.grid_columnconfigure(0, weight=1)
            ctk.CTkButton(btns, text="Dołącz", height=30, corner_radius=10, fg_color=GREEN, hover_color=GREEN_HOVER,
                          font=ctk.CTkFont(size=12, weight="bold"),
                          state="disabled" if not self.current or self.current["id"] in self.runs else "normal",
                          command=lambda a=s["address"]: self.launch(self.current["id"], a)).grid(
                row=0, column=0, sticky="ew", padx=(0, 6))
            eb = ctk.CTkButton(btns, text="", image=self.ic("edit", 14, "#DDDDDD"), width=32, height=30, corner_radius=10,
                               fg_color=CARD, hover_color="#2A2A31", border_width=1, border_color=BORDER,
                               command=lambda x=i: ServerDialog(self, x))
            eb.grid(row=0, column=1, padx=(0, 6))
            Tip(eb, "Edytuj")
            db = ctk.CTkButton(btns, text="", image=self.ic("trash", 14, "#E5706B"), width=32, height=30, corner_radius=10,
                               fg_color=CARD, hover_color="#3A1C1C", border_width=1, border_color="#4A2626",
                               command=lambda x=i: self.remove_server(x))
            db.grid(row=0, column=2)
            Tip(db, "Usuń")
        self._ping_servers()

    # --- status serwerów ---

    def _status_text(self, addr):
        c = self._srv_cache.get(addr)
        if c is None:
            return "●  Sprawdzam…", DIM
        res = c[1]
        if res.get("online"):
            players = f"{res['players']}/{res['max']}" if res.get("max") else str(res.get("players", 0))
            return f"●  Online  {players} graczy  •  {res['latency']} ms", GREEN
        return "●  Offline", "#E5706B"

    def _paint_status(self, addr):
        text, color = self._status_text(addr)
        for lbl in self._srv_labels.get(addr, []):
            try:
                lbl.configure(text=text, text_color=color)
            except tk.TclError:
                pass

    def _ping_servers(self, force=False):
        now = time.time()
        for s in self.cfg.get("servers", []):
            a = s["address"]
            c = self._srv_cache.get(a)
            if a in self._srv_pending or (c and now - c[0] < 30 and not force):
                continue
            self._srv_pending.add(a)
            if force:
                self._srv_cache.pop(a, None)
                self._paint_status(a)
            threading.Thread(target=self._ping_one, args=(a,), daemon=True).start()

    def _ping_one(self, addr):
        res = core.ping_server(addr)
        self.ui(self._ping_done, addr, res)

    def _ping_done(self, addr, res):
        self._srv_pending.discard(addr)
        self._srv_cache[addr] = (time.time(), res)
        self._paint_status(addr)

    # --- aktualizacje launchera (GitHub Releases) ---

    def _check_updates_bg(self, manual=False):
        repo = self.cfg.get("update_repo", "").strip()
        if not repo or not (manual or self.cfg.get("auto_update", True)):
            if manual:
                self.ui(mb.showinfo, "Aktualizacje", "Wpisz repozytorium GitHub (wlasciciel/repozytorium) w Ustawieniach.")
            return
        try:
            info = updater.check(repo, core.APP_VERSION)
        except Exception as e:  # noqa: BLE001
            if manual:
                msg = f"Nie udało się sprawdzić aktualizacji: {e}"
                self.ui(mb.showwarning, "Aktualizacje", msg)
            return
        if info:
            self.ui(self._show_update, info)
        elif manual:
            self.ui(mb.showinfo, "Aktualizacje", f"Masz najnowszą wersję ({core.APP_VERSION}).")

    def _show_update(self, info):
        self.update_info = info
        self.update_btn.configure(text=f"  Nowa wersja {info['tag']} - aktualizuj", image=self.ic("download", 16, "#CFF5DD"),
                                  compound="left")
        self.update_btn.pack(side="right")

    def _do_update(self):
        info = self.update_info
        if not info:
            return
        if updater.is_frozen() or not updater.source_asset(info):
            webbrowser.open(info["url"] or "https://github.com")
            return
        if not mb.askyesno("Aktualizacja", f"Zainstalować wersję {info['tag']}?\nPo aktualizacji uruchom launcher ponownie."):
            return

        def work():
            try:
                n = updater.apply_source_update(info, APP_DIR)
                self.ui(mb.showinfo, "Aktualizacja", f"Zaktualizowano ({n} plików). Zamknij i uruchom launcher ponownie.")
                self.ui(self.update_btn.pack_forget)
            except Exception as e:  # noqa: BLE001
                self.ui(mb.showerror, "Aktualizacja", str(e))
        threading.Thread(target=work, daemon=True).start()

    def _ping_tick(self):
        try:
            if self.side.winfo_ismapped():
                self._ping_servers()
        finally:
            self.after(45000, self._ping_tick)

    def save_server(self, idx, name, addr):
        servers = self.cfg.setdefault("servers", [])
        if idx is None:
            servers.append({"name": name, "address": addr})
        elif 0 <= idx < len(servers):
            servers[idx] = {"name": name, "address": addr}
        core.save_config(self.cfg)
        self.refresh_side()

    def remove_server(self, i):
        servers = self.cfg.get("servers", [])
        if 0 <= i < len(servers) and mb.askyesno("Usuń serwer", f"Usunąć „{servers[i]['name']}” z ulubionych?"):
            del servers[i]
            core.save_config(self.cfg)
            self.refresh_side()


if __name__ == "__main__":
    App().mainloop()
