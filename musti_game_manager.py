
import json
import sys
import os
import shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from urllib.parse import urlparse

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

CATALOG = BASE_DIR / "catalog.json"
GAMES_DIR = BASE_DIR / "Games"
COVERS_DIR = BASE_DIR / "Covers"

GAMES_DIR.mkdir(exist_ok=True)
COVERS_DIR.mkdir(exist_ok=True)


class MustiGameManager:
    def __init__(self, root):
        self.root = root
        self.root.title("Musti Game Manager")
        self.root.geometry("580x700")
        self.root.minsize(440, 580)

        self.game_file = ""
        self.cover_file = ""

        self.title_var = tk.StringVar()
        self.version_var = tk.StringVar(value="1.0")
        self.download_var = tk.StringVar()
        self.cover_url_var = tk.StringVar()

        self.build_ui()

    def build_ui(self):
        main = ttk.Frame(self.root, padding=18)
        main.pack(fill="both", expand=True)

        ttk.Label(
            main,
            text="MUSTI GAME MANAGER",
            font=("Arial", 20, "bold")
        ).pack(pady=12)

        ttk.Label(main, text="Oyun adı").pack(anchor="w")
        ttk.Entry(
            main, textvariable=self.title_var
        ).pack(fill="x", pady=5)

        ttk.Label(main, text="Sürüm").pack(anchor="w")
        ttk.Entry(
            main, textvariable=self.version_var
        ).pack(fill="x", pady=5)

        ttk.Label(main, text="Açıklama").pack(anchor="w")
        self.description = tk.Text(main, height=5)
        self.description.pack(fill="x", pady=5)

        ttk.Button(
            main,
            text="Oyun Dosyası Seç",
            command=self.choose_game
        ).pack(fill="x", pady=7)

        self.game_label = ttk.Label(
            main, text="Henüz oyun seçilmedi"
        )
        self.game_label.pack(anchor="w")

        ttk.Button(
            main,
            text="Kapak Resmi Seç",
            command=self.choose_cover
        ).pack(fill="x", pady=7)

        self.cover_label = ttk.Label(
            main, text="Henüz kapak seçilmedi"
        )
        self.cover_label.pack(anchor="w")

        ttk.Label(
            main, text="İndirme bağlantısı (isteğe bağlı)"
        ).pack(anchor="w", pady=(12, 0))

        ttk.Entry(
            main, textvariable=self.download_var
        ).pack(fill="x", pady=5)

        ttk.Label(
            main, text="Kapak bağlantısı (isteğe bağlı)"
        ).pack(anchor="w")

        ttk.Entry(
            main, textvariable=self.cover_url_var
        ).pack(fill="x", pady=5)

        ttk.Button(
            main,
            text="KATALOĞU AÇ",
            command=self.open_catalog
        ).pack(fill="x", pady=(18, 7))

        ttk.Button(
            main,
            text="OYUNU KATALOĞA EKLE",
            command=self.add_game
        ).pack(fill="x", pady=7)

        ttk.Label(
            main,
            text="Musti Depo | Musti Studios"
        ).pack(side="bottom", pady=12)

    def choose_game(self):
        path = filedialog.askopenfilename(
            title="Oyun dosyasını seç",
            filetypes=[
                ("Oyun dosyaları", "*.zip *.exe *.7z *.pbp"),
                ("Tüm dosyalar", "*.*")
            ]
        )

        if path:
            self.game_file = path
            self.game_label.config(
                text=Path(path).name
            )

    def choose_cover(self):
        path = filedialog.askopenfilename(
            title="Kapak resmi seç",
            filetypes=[
                ("Resimler", "*.png *.jpg *.jpeg *.webp")
            ]
        )

        if path:
            self.cover_file = path
            self.cover_label.config(
                text=Path(path).name
            )

    def valid_url(self, value):
        if not value:
            return True

        parsed = urlparse(value)
        return (
            parsed.scheme == "https"
            and bool(parsed.netloc)
        )

    def load_catalog(self):
        if not CATALOG.exists():
            return {"games": []}

        try:
            with open(CATALOG, "r", encoding="utf-8") as f:
                data = json.load(f)

            if isinstance(data, list):
                return {"games": data}

            if isinstance(data, dict) and isinstance(
                data.get("games"), list
            ):
                return data

            raise ValueError("Katalog biçimi hatalı.")

        except Exception as error:
            messagebox.showerror(
                "Hata", f"Katalog okunamadı:\n{error}"
            )
            return None

    def add_game(self):
        name = self.title_var.get().strip()
        version = self.version_var.get().strip() or "1.0"
        description = self.description.get(
            "1.0", "end"
        ).strip()

        download_url = self.download_var.get().strip()
        cover_url = self.cover_url_var.get().strip()

        if not name:
            messagebox.showwarning(
                "Eksik bilgi", "Oyun adını yaz."
            )
            return

        if download_url and not self.valid_url(download_url):
            messagebox.showwarning(
                "Bağlantı hatası",
                "İndirme bağlantısı HTTPS olmalı."
            )
            return

        if cover_url and not self.valid_url(cover_url):
            messagebox.showwarning(
                "Bağlantı hatası",
                "Kapak bağlantısı HTTPS olmalı."
            )
            return

        if not download_url and not self.game_file:
            messagebox.showwarning(
                "Eksik dosya",
                "Bir oyun dosyası seç veya indirme bağlantısı gir."
            )
            return

        catalog = self.load_catalog()
        if catalog is None:
            return

        for game in catalog["games"]:
            if game.get("title", "").lower() == name.lower():
                messagebox.showwarning(
                    "Mevcut oyun",
                    "Bu oyun zaten katalogda bulunuyor."
                )
                return

        local_game = ""

        if self.game_file:
            source = Path(self.game_file)
            destination = GAMES_DIR / source.name

            try:
                if source.resolve() != destination.resolve():
                    shutil.copy2(source, destination)
                local_game = f"Games/{destination.name}"
            except Exception as error:
                messagebox.showerror(
                    "Dosya kopyalama hatası", str(error)
                )
                return

        cover = cover_url

        if self.cover_file:
            source = Path(self.cover_file)
            destination = COVERS_DIR / source.name

            try:
                if source.resolve() != destination.resolve():
                    shutil.copy2(source, destination)
                cover = f"Covers/{destination.name}"
            except Exception as error:
                messagebox.showerror(
                    "Kapak kopyalama hatası", str(error)
                )
                return

        game = {
            "title": name,
            "version": version,
            "description": description,
            "url": download_url,
            "cover": cover,
            "local_file": local_game
        }

        catalog["games"].append(game)

        try:
            with open(CATALOG, "w", encoding="utf-8") as f:
                json.dump(
                    catalog,
                    f,
                    ensure_ascii=False,
                    indent=4
                )

            messagebox.showinfo(
                "Başarılı",
                "Oyun kataloğa eklendi!\n\n"
                "catalog.json dosyası güncellendi."
            )

            self.title_var.set("")
            self.version_var.set("1.0")
            self.download_var.set("")
            self.cover_url_var.set("")
            self.description.delete("1.0", "end")
            self.game_file = ""
            self.cover_file = ""
            self.game_label.config(text="Henüz oyun seçilmedi")
            self.cover_label.config(text="Henüz kapak seçilmedi")

        except Exception as error:
            messagebox.showerror(
                "Kayıt hatası", str(error)
            )

    def open_catalog(self):
        if not CATALOG.exists():
            messagebox.showinfo(
                "Bilgi",
                "Henüz catalog.json oluşturulmamış."
            )
            return

        os.startfile(str(CATALOG))


if __name__ == "__main__":
    root = tk.Tk()
    app = MustiGameManager(root)
    root.mainloop()

