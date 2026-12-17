import json
import os
import hashlib
import threading
import urllib.request
import urllib.parse
import zipfile
import shutil
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from pathlib import Path

APP_NAME = "MustiLauncher"
DATA_DIR = Path(os.getenv("APPDATA", Path.home())) / APP_NAME
DATA_DIR.mkdir(parents=True, exist_ok=True)
CATALOG_FILE = DATA_DIR / "catalog.json"
ADMIN_FILE = DATA_DIR / "admin.sha256"
DEFAULT_FOLDER_FILE = DATA_DIR / "default_folder.txt"
REMOTE_CATALOG_URL_FILE = DATA_DIR / "remote_catalog_url.txt"
DOWNLOAD_DIR = Path.home() / "Downloads" / APP_NAME

BG = "#101318"
SIDEBAR = "#171d26"
PANEL = "#1c2531"
PANEL2 = "#263343"
RED = "#df3948"
WHITE = "#f1f4f8"
MUTED = "#aab5c2"
GREEN = "#55c58a"


def load_catalog():
    """Yerel önbelleği yükler; hem liste hem de {"games": [...]} biçimini destekler."""
    if not CATALOG_FILE.exists():
        return []
    try:
        data = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("games", [])
        return data if isinstance(data, list) else []
    except Exception:
        return []


def google_drive_direct_url(url):
    """Yaygın Google Drive paylaşım bağlantılarını indirme bağlantısına çevirir."""
    parsed = urllib.parse.urlparse(url.strip())
    if "drive.google.com" not in parsed.netloc:
        return url.strip()

    file_id = None
    parts = parsed.path.strip("/").split("/")
    if "d" in parts:
        try:
            file_id = parts[parts.index("d") + 1]
        except IndexError:
            file_id = None
    if not file_id:
        file_id = urllib.parse.parse_qs(parsed.query).get("id", [None])[0]

    if not file_id:
        raise ValueError("Google Drive bağlantısından dosya kimliği bulunamadı.")
    return "https://drive.google.com/uc?export=download&id=" + urllib.parse.quote(file_id)


def save_catalog(items):
    CATALOG_FILE.write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def hash_password(password):
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def safe_extract_zip(zip_path, destination):
    """Extract ZIP entries only inside destination (prevents path traversal)."""
    destination = Path(destination).resolve()
    with zipfile.ZipFile(zip_path, "r") as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()
            if target != destination and destination not in target.parents:
                raise ValueError("ZIP arşivinde güvenli olmayan dosya yolu bulundu.")
        archive.extractall(destination)


class MustiLauncher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MustiLauncher")
        self.geometry("1120x720")
        self.minsize(900, 600)
        self.configure(bg=BG)
        self.catalog = load_catalog()
        self.is_admin = False
        self.selected_index = None
        self.busy = False
        self._style()
        self._build()
        self.refresh_games()

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Treeview", background=PANEL, foreground=WHITE,
            fieldbackground=PANEL, rowheight=34, borderwidth=0,
            font=("Segoe UI", 10)
        )
        style.configure(
            "Treeview.Heading", background=SIDEBAR, foreground=WHITE,
            font=("Segoe UI", 9, "bold"), relief="flat"
        )
        style.map("Treeview", background=[("selected", "#394b60")],
                  foreground=[("selected", WHITE)])
        style.configure("TProgressbar", troughcolor=PANEL2,
                        background=RED, bordercolor=PANEL2, lightcolor=RED,
                        darkcolor=RED)

    def button(self, parent, text, command, primary=False):
        return tk.Button(
            parent, text=text, command=command,
            bg=RED if primary else PANEL2, fg=WHITE,
            activebackground="#b92d3a", activeforeground=WHITE,
            relief="flat", bd=0, padx=15, pady=9,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        )

    def label(self, parent, text, size=10, color=WHITE, bold=False, **kwargs):
        return tk.Label(
            parent, text=text, bg=kwargs.pop("bg", PANEL),
            fg=color, font=("Segoe UI", size, "bold" if bold else "normal"),
            **kwargs
        )

    def _build(self):
        header = tk.Frame(self, bg=BG, padx=22, pady=16)
        header.pack(fill="x")
        self.label(header, "MUSTI", 23, WHITE, True, bg=BG).pack(side="left")
        self.label(header, "GAMING", 23, RED, True, bg=BG).pack(side="left", padx=(7, 0))
        self.label(header, "GAME LIBRARY", 9, MUTED, True, bg=BG).pack(side="left", padx=25)
        self.admin_status = self.label(header, "MAĞAZA", 9, MUTED, True, bg=BG)
        self.admin_status.pack(side="right", padx=12)
        self.button(header, "Yönetici Girişi", self.admin_login).pack(side="right")
        self.button(header, "Online Mağazayı Yenile", self.refresh_online_catalog).pack(
            side="right", padx=(0, 8)
        )

        hero = tk.Frame(self, bg=PANEL, padx=22, pady=18)
        hero.pack(fill="x", padx=22)
        self.label(hero, "Oyun kütüphanen", 20, WHITE, True).pack(anchor="w")
        self.label(
            hero, "Oyun seç, kurulum klasörünü belirle ve hazır olduğunda başlat.",
            10, MUTED
        ).pack(anchor="w", pady=(5, 0))

        content = tk.Frame(self, bg=BG, padx=22, pady=18)
        content.pack(fill="both", expand=True)

        left = tk.Frame(content, bg=SIDEBAR, width=275)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.label(left, "KÜTÜPHANE", 10, MUTED, True, bg=SIDEBAR).pack(
            anchor="w", padx=16, pady=(17, 10)
        )
        self.game_list = tk.Listbox(
            left, bg=SIDEBAR, fg=WHITE, selectbackground="#394b60",
            selectforeground=WHITE, relief="flat", bd=0,
            font=("Segoe UI", 10), activestyle="none",
            highlightthickness=0
        )
        self.game_list.pack(fill="both", expand=True, padx=8, pady=(0, 10))
        self.game_list.bind("<<ListboxSelect>>", self.on_select)
        self.count_label = self.label(left, "0 oyun", 9, MUTED, bg=SIDEBAR)
        self.count_label.pack(anchor="w", padx=16, pady=(0, 15))

        right = tk.Frame(content, bg=PANEL, padx=22, pady=20)
        right.pack(side="left", fill="both", expand=True, padx=(14, 0))
        self.game_title = self.label(right, "Bir oyun seç", 22, WHITE, True)
        self.game_title.pack(anchor="w")
        self.game_version = self.label(right, "", 9, MUTED, bg=PANEL)
        self.game_version.pack(anchor="w", pady=(4, 14))

        self.description = tk.Label(
            right, text="Kütüphanenden bir oyun seçtiğinde açıklaması burada görünecek.",
            bg=PANEL, fg=MUTED, font=("Segoe UI", 10),
            justify="left", anchor="nw", wraplength=690, height=4
        )
        self.description.pack(fill="x", anchor="w")

        tk.Frame(right, bg="#354252", height=1).pack(fill="x", pady=14)

        self.label(right, "KURULUM KLASÖRÜ", 9, MUTED, True).pack(anchor="w")
        folder_row = tk.Frame(right, bg=PANEL)
        folder_row.pack(fill="x", pady=(7, 5))
        self.folder_var = tk.StringVar()
        self.folder_entry = tk.Entry(
            folder_row, textvariable=self.folder_var, bg=PANEL2, fg=WHITE,
            insertbackground=WHITE, relief="flat", font=("Segoe UI", 9)
        )
        self.folder_entry.pack(side="left", fill="x", expand=True, ipady=9)
        self.button(folder_row, "+", self.choose_folder).pack(side="left", padx=(8, 0))
        self.label(
            right, "ZIP oyun arşivleri seçtiğin klasöre çıkarılır. EXE kurulum dosyaları klasöre indirilir; kurulumunu kendin başlatırsın.",
            8, MUTED, wraplength=680, justify="left"
        ).pack(anchor="w", pady=(2, 14))

        actions = tk.Frame(right, bg=PANEL)
        actions.pack(fill="x")
        self.install_button = self.button(actions, "Oyunu İndir / Kur", self.install_selected, True)
        self.install_button.pack(side="left")
        self.play_button = self.button(actions, "OYNA", self.play_selected)
        self.play_button.pack(side="left", padx=8)
        self.exe_button = self.button(actions, "Oyun EXE'sini Seç", self.choose_executable)
        self.exe_button.pack(side="left")
        self.local_add_button = self.button(
            actions, "Bilgisayardan Oyun Ekle", self.add_local_game
        )
        self.local_add_button.pack(side="left", padx=8)

        self.status_var = tk.StringVar(value="Hazır")
        self.status_label = self.label(right, "", 9, MUTED)
        self.status_label.config(textvariable=self.status_var)
        self.status_label.pack(anchor="w", pady=(16, 5))
        self.progress = ttk.Progressbar(right, mode="determinate", maximum=100)
        self.progress.pack(fill="x")

        self.admin_actions = tk.Frame(right, bg=PANEL)
        self.button(self.admin_actions, "Oyun Ekle", self.add_game, True).pack(side="left")
        self.button(self.admin_actions, "Oyunu Kaldır", self.remove_game).pack(side="left", padx=8)
        self.admin_actions.pack(anchor="w", pady=(20, 0))
        self.admin_actions.pack_forget()

        footer = self.label(
            self, "Musti Gaming  •  MustiLauncher  •  Windows 10 / 11",
            8, "#778391", bg=BG
        )
        footer.pack(pady=(0, 10))

    def refresh_games(self):
        self.catalog = load_catalog()
        self.game_list.delete(0, tk.END)
        for game in self.catalog:
            title = game.get("title", "İsimsiz")
            self.game_list.insert(tk.END, "  " + title)
        self.count_label.config(text=f"{len(self.catalog)} oyun")
        if self.catalog:
            self.game_list.selection_set(0)
            self.show_game(0)
        else:
            self.selected_index = None
            self.game_title.config(text="Henüz oyun eklenmedi")
            self.game_version.config(text="")
            self.description.config(text="Bilgisayardan Oyun Ekle düğmesiyle kendi oyun dosyalarını kütüphanene ekleyebilirsin.")
            saved_folder = DEFAULT_FOLDER_FILE.read_text(encoding="utf-8").strip() if DEFAULT_FOLDER_FILE.exists() else ""
            self.folder_var.set(saved_folder)
            self.status_var.set("Kütüphane boş — Bilgisayardan Oyun Ekle ile başlayabilirsin")

    def refresh_online_catalog(self):
        """Herkese açık Google Drive catalog.json dosyasını indirip yerel listeyi yeniler."""
        saved_url = (
            REMOTE_CATALOG_URL_FILE.read_text(encoding="utf-8").strip()
            if REMOTE_CATALOG_URL_FILE.exists() else ""
        )
        url = simpledialog.askstring(
            "Online mağaza",
            "Google Drive'daki catalog.json dosyasının paylaşım bağlantısını yapıştır:",
            initialvalue=saved_url,
            parent=self
        )
        if not url:
            return
        url = url.strip()
        if not url.startswith("https://"):
            messagebox.showerror("Bağlantı hatası", "HTTPS bağlantısı gerekli.", parent=self)
            return
        REMOTE_CATALOG_URL_FILE.write_text(url, encoding="utf-8")
        self._set_busy(True, "Online mağaza yükleniyor...")
        threading.Thread(target=self._fetch_online_catalog, args=(url,), daemon=True).start()

    def _fetch_online_catalog(self, url):
        try:
            direct_url = google_drive_direct_url(url)
            request = urllib.request.Request(
                direct_url, headers={"User-Agent": "MustiLauncher/1.2"}
            )
            with urllib.request.urlopen(request, timeout=45) as response:
                raw = response.read()
            data = json.loads(raw.decode("utf-8-sig"))
            if isinstance(data, dict):
                games = data.get("games", [])
            else:
                games = data
            if not isinstance(games, list):
                raise ValueError("catalog.json içinde 'games' listesi bulunamadı.")

            # Kullanıcının bilgisayarındaki kurulum ve EXE bilgilerini koru.
            old_by_title = {
                str(g.get("title", "")).casefold(): g for g in self.catalog
                if isinstance(g, dict)
            }
            clean_games = []
            for item in games:
                if not isinstance(item, dict) or not item.get("title") or not item.get("url"):
                    continue
                game = dict(item)
                previous = old_by_title.get(str(game["title"]).casefold(), {})
                for key in ("install_dir", "executable"):
                    if previous.get(key):
                        game[key] = previous[key]
                clean_games.append(game)

            # Bilgisayardan eklenen yerel oyunları online yenilemede koru.
            remote_titles = {str(g.get("title", "")).casefold() for g in clean_games}
            for previous_game in self.catalog:
                if not isinstance(previous_game, dict):
                    continue
                if previous_game.get("local_type"):
                    title_key = str(previous_game.get("title", "")).casefold()
                    if title_key and title_key not in remote_titles:
                        clean_games.append(previous_game)
                        remote_titles.add(title_key)

            if not clean_games and games:
                raise ValueError("Katalogdaki oyun kayıtları geçerli görünmüyor.")
            self.catalog = clean_games
            save_catalog(self.catalog)
            self.after(0, self._online_catalog_success)
        except Exception as exc:
            self.after(0, lambda err=str(exc): self._online_catalog_error(err))

    def _online_catalog_success(self):
        self._set_busy(False, "Online mağaza güncellendi.")
        self.progress["value"] = 0
        self.refresh_games()
        messagebox.showinfo(
            "Musti Depo",
            f"Online katalog yüklendi. {len(self.catalog)} oyun bulundu.",
            parent=self
        )

    def _online_catalog_error(self, error):
        self._set_busy(False, "Online mağaza yüklenemedi.")
        self.progress["value"] = 0
        messagebox.showerror(
            "Online mağaza hatası",
            "Katalog indirilemedi. Dosyanın Google Drive paylaşımının "
            "'Bağlantıya sahip olan herkes' olarak ayarlı olduğundan emin ol.\\n\\n"
            + error,
            parent=self
        )

    def on_select(self, _event=None):
        selected = self.game_list.curselection()
        if selected:
            self.show_game(selected[0])

    def show_game(self, index):
        if index < 0 or index >= len(self.catalog):
            return
        self.selected_index = index
        game = self.catalog[index]
        self.game_title.config(text=game.get("title", "İsimsiz"))
        version = game.get("version", "")
        self.game_version.config(text=f"SÜRÜM  {version}" if version else "SÜRÜM BELİRTİLMEDİ")
        self.description.config(
            text=game.get("description", "Bu oyun için henüz açıklama eklenmemiş.")
        )
        self.folder_var.set(game.get("install_dir", ""))
        installed = bool(game.get("executable")) and Path(game.get("executable", "")).is_file()
        self.status_var.set("Yüklü ve başlatılmaya hazır" if installed else "Kurulum klasörü seçebilirsin")

    def current_game(self):
        if self.selected_index is None or self.selected_index >= len(self.catalog):
            return None
        return self.catalog[self.selected_index]

    def choose_folder(self):
        # Klasör seçimi oyun seçilmeden de çalışır.
        game = self.current_game()
        current = self.folder_var.get().strip()
        initial = (
            (game.get("install_dir") if game else "")
            or current
            or str(Path.home())
        )

        try:
            self.lift()
            self.focus_force()
            folder = filedialog.askdirectory(
                parent=self,
                title="Oyunların indirileceği / kurulacağı klasörü seç",
                initialdir=initial if Path(initial).is_dir() else str(Path.home()),
                mustexist=True
            )
        except Exception as exc:
            messagebox.showerror("Klasör seçilemedi", str(exc), parent=self)
            return

        if not folder:
            self.status_var.set("Klasör seçimi iptal edildi")
            return

        selected = Path(folder)
        if not selected.is_dir():
            messagebox.showerror("Geçersiz klasör", "Seçilen konum bir klasör değil.", parent=self)
            return

        self.folder_var.set(str(selected))
        if game:
            game["install_dir"] = str(selected)
            save_catalog(self.catalog)
            self.status_var.set("Bu oyun için klasör kaydedildi")
        else:
            DEFAULT_FOLDER_FILE.write_text(str(selected), encoding="utf-8")
            self.status_var.set("Varsayılan oyun klasörü kaydedildi")

    def choose_executable(self):
        game = self.current_game()
        if not game:
            messagebox.showinfo("Oyun seç", "Önce bir oyun seç.")
            return
        initial = self.folder_var.get().strip() or str(Path.home())
        path = filedialog.askopenfilename(
            title="Oyunun çalıştırılabilir EXE dosyasını seç",
            initialdir=initial,
            filetypes=[("Windows uygulaması", "*.exe"), ("Tüm dosyalar", "*.*")]
        )
        if path:
            game["executable"] = path
            if not game.get("install_dir"):
                game["install_dir"] = str(Path(path).parent)
                self.folder_var.set(game["install_dir"])
            save_catalog(self.catalog)
            self.status_var.set("Oyun dosyası kaydedildi")

    def _set_busy(self, busy, message):
        self.busy = busy
        if busy:
            self.progress["value"] = 0
            self.install_button.config(state="disabled")
        else:
            self.install_button.config(state="normal")
        self.status_var.set(message)

    def install_selected(self):
        game = self.current_game()
        if not game:
            messagebox.showinfo("Oyun seç", "Önce bir oyun seç.")
            return
        url = game.get("url", "").strip()
        folder = self.folder_var.get().strip()
        if not url.startswith("https://"):
            messagebox.showerror("Bağlantı hatası", "Bu oyun için HTTPS indirme bağlantısı eklenmemiş.")
            return
        if not folder:
            messagebox.showwarning("Klasör seç", "Önce açıklamanın altındaki 'Klasör Seç' düğmesiyle kurulum klasörünü belirle.")
            return
        if self.busy:
            return
        try:
            url = google_drive_direct_url(url)
        except Exception as exc:
            messagebox.showerror("Bağlantı hatası", str(exc), parent=self)
            return
        game["install_dir"] = folder
        save_catalog(self.catalog)
        threading.Thread(
            target=self._download_and_install,
            args=(self.selected_index, url, folder),
            daemon=True
        ).start()

    def _download_and_install(self, index, url, folder):
        try:
            self.after(0, lambda: self._set_busy(True, "İndiriliyor..."))
            Path(folder).mkdir(parents=True, exist_ok=True)
            parsed_name = Path(urllib.parse.urlparse(url).path).name or "game-download.zip"
            download_path = DOWNLOAD_DIR / parsed_name
            DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
            request = urllib.request.Request(url, headers={"User-Agent": "MustiLauncher/1.1"})
            with urllib.request.urlopen(request, timeout=60) as response, open(download_path, "wb") as out:
                total = int(response.headers.get("Content-Length", 0) or 0)
                downloaded = 0
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        percent = min(100, downloaded * 100 / total)
                        self.after(
                            0,
                            lambda value=percent: self.progress.configure(value=value)
                        )
            if zipfile.is_zipfile(download_path):
                self.after(0, lambda: self._set_busy(True, "Arşiv açılıyor..."))
                safe_extract_zip(download_path, folder)
                self.after(0, lambda: self._finish_install(
                    index, f"Arşiv {folder} klasörüne çıkarıldı. Şimdi 'Oyun EXE'sini Seç' ile çalıştırma dosyasını belirle."
                ))
            else:
                target = Path(folder) / download_path.name
                shutil.copy2(download_path, target)
                self.after(0, lambda: self._finish_install(
                    index, f"Dosya indirildi: {target}. Bu bir ZIP değil; gerekiyorsa kurulumunu kendin tamamla."
                ))
        except Exception as exc:
            self.after(0, lambda err=str(exc): self._finish_error(err))

    def _finish_install(self, index, message):
        self._set_busy(False, message)
        if 0 <= index < len(self.catalog):
            self.show_game(index)
            self.game_list.selection_clear(0, tk.END)
            self.game_list.selection_set(index)

    def _finish_error(self, error):
        self._set_busy(False, "İşlem başarısız")
        messagebox.showerror("İndirme / kurulum hatası", error)

    def play_selected(self):
        game = self.current_game()
        if not game:
            messagebox.showinfo("Oyun seç", "Önce bir oyun seç.")
            return
        executable = game.get("executable", "").strip()
        if not executable:
            messagebox.showinfo(
                "Oyun dosyası seçilmedi",
                "Önce oyunu indirip kur. Ardından 'Oyun EXE'sini Seç' düğmesiyle oyunun .exe dosyasını seç."
            )
            return
        path = Path(executable)
        if not path.is_file():
            messagebox.showerror("Dosya bulunamadı", "Kayıtlı oyun EXE dosyası bulunamadı. Yeniden seç.")
            return
        try:
            os.startfile(str(path))
        except Exception as exc:
            messagebox.showerror("Başlatılamadı", str(exc))

    def add_local_game(self):
        """Bilgisayardaki EXE veya ZIP paketini isim vererek kütüphaneye ekler."""
        win = tk.Toplevel(self)
        win.title("Bilgisayardan Oyun Ekle")
        win.configure(bg=PANEL)
        win.geometry("560x300")
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()

        form = tk.Frame(win, bg=PANEL, padx=24, pady=20)
        form.pack(fill="both", expand=True)

        self.label(form, "OYUN ADI", 9, MUTED, True).pack(anchor="w")
        name_var = tk.StringVar()
        name_entry = tk.Entry(
            form, textvariable=name_var, bg=PANEL2, fg=WHITE,
            insertbackground=WHITE, relief="flat", font=("Segoe UI", 10)
        )
        name_entry.pack(fill="x", ipady=9, pady=(6, 16))

        self.label(form, "OYUN DOSYASI (.EXE veya .ZIP)", 9, MUTED, True).pack(anchor="w")
        file_var = tk.StringVar()
        file_row = tk.Frame(form, bg=PANEL)
        file_row.pack(fill="x", pady=(6, 8))
        file_entry = tk.Entry(
            file_row, textvariable=file_var, bg=PANEL2, fg=WHITE,
            insertbackground=WHITE, relief="flat", font=("Segoe UI", 9)
        )
        file_entry.pack(side="left", fill="x", expand=True, ipady=9)

        def browse():
            selected = filedialog.askopenfilename(
                parent=win,
                title="Oyun dosyasını seç",
                filetypes=[
                    ("Desteklenen oyun dosyaları", "*.exe *.zip"),
                    ("Windows uygulaması", "*.exe"),
                    ("ZIP arşivi", "*.zip"),
                    ("Tüm dosyalar", "*.*"),
                ],
            )
            if selected:
                file_var.set(selected)
                if not name_var.get().strip():
                    name_var.set(Path(selected).stem)

        self.button(file_row, "Dosya Seç", browse).pack(side="left", padx=(8, 0))
        self.label(
            form,
            "ZIP seçersen güvenli şekilde MustiLauncher'ın yerel oyun klasörüne çıkarılır. "
            "EXE seçersen seçilen dosya kütüphaneye kaydedilir.",
            8, MUTED, wraplength=500, justify="left"
        ).pack(anchor="w", pady=(4, 12))

        def add():
            title = name_var.get().strip()
            chosen = Path(file_var.get().strip()).expanduser()
            if not title:
                messagebox.showwarning("Oyun adı gerekli", "Önce oyun adını yaz.", parent=win)
                return
            if not chosen.is_file():
                messagebox.showwarning("Dosya seç", "Geçerli bir EXE veya ZIP dosyası seç.", parent=win)
                return

            suffix = chosen.suffix.lower()
            if suffix not in (".exe", ".zip"):
                messagebox.showerror("Desteklenmeyen dosya", "Şimdilik yalnızca .exe ve .zip destekleniyor.", parent=win)
                return

            if any(str(g.get("title", "")).casefold() == title.casefold()
                   for g in self.catalog if isinstance(g, dict)):
                messagebox.showwarning("Aynı isim", "Bu isimde bir oyun zaten kütüphanede.", parent=win)
                return

            try:
                if suffix == ".exe":
                    game = {
                        "title": title,
                        "version": "Yerel",
                        "description": "Bilgisayardan eklenen oyun.",
                        "url": "",
                        "cover": "",
                        "install_dir": str(chosen.parent),
                        "executable": str(chosen),
                        "local_file": str(chosen),
                        "local_type": "exe",
                    }
                else:
                    local_root = DATA_DIR / "LocalGames"
                    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("._") or "Game"
                    game_folder = local_root / safe_name
                    if game_folder.exists() and any(game_folder.iterdir()):
                        messagebox.showwarning(
                            "Klasör zaten var",
                            "Bu oyun için yerel klasör zaten dolu. Önce oyunu kütüphaneden kaldırın "
                            "veya farklı bir oyun adı kullanın.",
                            parent=win,
                        )
                        return
                    game_folder.mkdir(parents=True, exist_ok=True)
                    if not zipfile.is_zipfile(chosen):
                        raise ValueError("Seçilen dosya geçerli bir ZIP arşivi değil.")
                    safe_extract_zip(chosen, game_folder)
                    exe_candidates = list(game_folder.rglob("*.exe"))
                    executable = str(exe_candidates[0]) if len(exe_candidates) == 1 else ""
                    game = {
                        "title": title,
                        "version": "Yerel ZIP",
                        "description": "Bilgisayardan eklenen ZIP paketi.",
                        "url": "",
                        "cover": "",
                        "install_dir": str(game_folder),
                        "executable": executable,
                        "local_file": str(chosen),
                        "local_type": "zip",
                    }

                self.catalog.append(game)
                save_catalog(self.catalog)
                win.destroy()
                self.refresh_games()
                messagebox.showinfo(
                    "Oyun eklendi",
                    f"{title} MustiLauncher kütüphanesine eklendi.",
                    parent=self,
                )
            except Exception as exc:
                messagebox.showerror("Oyun eklenemedi", str(exc), parent=win)

        self.button(form, "Oyunu Ekle", add, True).pack(anchor="e", pady=(8, 0))
        name_entry.focus_set()

    def admin_login(self):
        if not ADMIN_FILE.exists():
            self.setup_admin()
            return
        win = tk.Toplevel(self)
        win.title("Yönetici Girişi")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()
        self.label(win, "Yönetici şifresi", 12, WHITE, True).pack(padx=24, pady=(22, 8))
        entry = tk.Entry(win, show="*", width=30, bg=PANEL2, fg=WHITE,
                         insertbackground=WHITE, relief="flat")
        entry.pack(padx=24, pady=8, ipady=7)
        entry.focus_set()

        def check():
            saved = ADMIN_FILE.read_text(encoding="utf-8").strip()
            if hash_password(entry.get()) == saved:
                self.is_admin = True
                self.admin_status.config(text="YÖNETİCİ MODU", fg=RED)
                self.admin_actions.pack(anchor="w", pady=(20, 0))
                win.destroy()
            else:
                messagebox.showerror("Hatalı şifre", "Şifre doğru değil.", parent=win)

        self.button(win, "Giriş Yap", check, True).pack(pady=(8, 22))
        entry.bind("<Return>", lambda _e: check())

    def setup_admin(self):
        win = tk.Toplevel(self)
        win.title("Yönetici Hesabı Oluştur")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()
        self.label(win, "İlk yönetici şifreni belirle", 12, WHITE, True).pack(
            padx=24, pady=(22, 8)
        )
        self.label(
            win, "Bu prototipte şifre bu Windows hesabında saklanır.",
            9, MUTED, bg=PANEL, wraplength=310
        ).pack(padx=20)
        entry = tk.Entry(win, show="*", width=30, bg=PANEL2, fg=WHITE,
                         insertbackground=WHITE, relief="flat")
        entry.pack(padx=24, pady=12, ipady=7)

        def create():
            password = entry.get()
            if len(password) < 8:
                messagebox.showwarning("Şifre kısa", "En az 8 karakter kullan.", parent=win)
                return
            ADMIN_FILE.write_text(hash_password(password), encoding="utf-8")
            self.is_admin = True
            self.admin_status.config(text="YÖNETİCİ MODU", fg=RED)
            self.admin_actions.pack(anchor="w", pady=(20, 0))
            win.destroy()
            messagebox.showinfo("Hazır", "Yönetici hesabı oluşturuldu.")

        self.button(win, "Hesap Oluştur", create, True).pack(pady=(0, 22))
        entry.bind("<Return>", lambda _e: create())

    def add_game(self):
        if not self.is_admin:
            return
        win = tk.Toplevel(self)
        win.title("Yeni Oyun Ekle")
        win.configure(bg=PANEL)
        win.geometry("520x500")
        win.transient(self)
        win.grab_set()
        fields = {}
        labels = [
            ("Oyun adı", "title"),
            ("Sürüm", "version"),
            ("Açıklama", "description"),
            ("İndirme bağlantısı (HTTPS, tercihen ZIP)", "url"),
            ("Kapak görseli bağlantısı (isteğe bağlı)", "cover"),
        ]
        form = tk.Frame(win, bg=PANEL, padx=22, pady=18)
        form.pack(fill="both", expand=True)
        for label_text, key in labels:
            self.label(form, label_text, 9, WHITE, True).pack(anchor="w", pady=(7, 3))
            entry = tk.Entry(form, bg=PANEL2, fg=WHITE, insertbackground=WHITE,
                             relief="flat")
            entry.pack(fill="x", ipady=6)
            fields[key] = entry

        def save():
            game = {key: entry.get().strip() for key, entry in fields.items()}
            if not game["title"] or not game["url"].startswith("https://"):
                messagebox.showwarning(
                    "Eksik bilgi", "Oyun adı ve HTTPS indirme bağlantısı gerekli.", parent=win
                )
                return
            game["install_dir"] = ""
            game["executable"] = ""
            self.catalog.append(game)
            save_catalog(self.catalog)
            win.destroy()
            self.refresh_games()

        self.button(form, "Mağazada Yayınla", save, True).pack(anchor="e", pady=18)

    def remove_game(self):
        game = self.current_game()
        if not self.is_admin or game is None:
            messagebox.showinfo("Oyun seç", "Önce kaldırmak istediğin oyunu seç.")
            return
        if messagebox.askyesno(
            "Oyunu kaldır", f"{game.get('title')} mağazadan kaldırılsın mı?\n"
                            "Bilgisayarındaki oyun dosyaları silinmez."
        ):
            self.catalog.pop(self.selected_index)
            save_catalog(self.catalog)
            self.refresh_games()


if __name__ == "__main__":
    app = MustiLauncher()
    app.mainloop()
