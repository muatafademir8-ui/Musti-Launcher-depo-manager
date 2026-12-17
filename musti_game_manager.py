
import json
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from urllib.parse import urlparse

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent
else:
    BASE_DIR = Path(__file__).resolve().parent

CATALOG = BASE_DIR / "catalog.json"

class MustiGameManager:
    def __init__(self, root):
        self.root = root
        self.root.title("Musti Game Manager")
        self.root.geometry("560x650")
        self.root.minsize(420, 550)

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
            main, text="MUSTI GAME MANAGER",
            font=("Arial", 19, "bold")
        ).pack(pady=12)

        ttk.Label(main, text="Oyun adı").pack(anchor="w")
        ttk.Entry(main, textvariable=self.title_var).pack(fill="x", pady=5)

        ttk.Label(main, text="Sürüm").pack(anchor="w")
        ttk.Entry(main, textvariable=self.version_var).pack(fill="x", pady=5)

        ttk.Label(main, text="Açıklama").pack(anchor="w")
        self.description = tk.Text(main, height=5)
        self.description.pack(fill="x", pady=5)

        ttk.Button(
            main, text="Oyun Dosyası Seç",
            command=self.choose_game
        ).pack(fill="x", pady=7)

        self.game_label = ttk.Label(main, text="Henüz dosya seçilmedi")
        self.game_label.pack(anchor="w")

        ttk.Button(
            main, text="Kapak Resmi Seç",
            command=self.choose_cover
        ).pack(fill="x", pady=7)

        self.cover_label = ttk.Label(main, text="Henüz resim seçilmedi")
        self.cover_label.pack(anchor="w")

        ttk.Label(main, text="İndirme bağlantısı (HTTPS)").pack(anchor="w", pady=(12, 0))
        ttk.Entry(main, textvariable=self.download_var).pack(fill="x", pady=5)

        ttk.Label(main, text="Kapak resmi bağlantısı (HTTPS)").pack(anchor="w")
        ttk.Entry(main, textvariable=self.cover_url_var).pack(fill="x", pady=5)

        ttk.Button(
            main, text="KATALOĞU AÇ",
            command=self.open_catalog
        ).pack(fill="x", pady=(18, 7))

        ttk.Button(
            main, text="OYUNU KATALOĞA EKLE",
            command=self.add_game
        ).pack(fill="x", pady=7)

        ttk.Label(
            main,
            text="Musti Depo | Musti Studios",
            font=("Arial", 9)
        ).pack(side="bottom", pady=12)

    def choose_game(self):
        path = filedialog.askopenfilename(
            title="Oyun dosyasını seç",
            filetypes=[
                ("Oyun dosyaları", "*.zip *.exe *.7z"),
                ("Tüm dosyalar", "*.*")
            ]
        )
        if path:
            self.game_file = path
            self.game_label.config(text=Path(path).name)

    def choose_cover(self):
        path = filedialog.askopenfilename(
            title="Kapak resmi seç",
            filetypes=[
                ("Resimler", "*.png *.jpg *.jpeg *.webp")
            ]
        )
        if path:
            self.cover_file = path
            self.cover_label.config(text=Path(path).name)

    def valid_url(self, value):
        parsed = urlparse(value)
        return parsed.scheme == "https" and bool(parsed.netloc)

    def load_catalog(self):
        if not CATALOG.exists():
            return {"games": []}

        try:
            with open(CATALOG, "r", encoding="utf-8") as file:
                data = json.load(file)

            if isinstance(data, list):
                return {"games": data}

            if isinstance(data, dict) and isinstance(data.get("games"), list):
                return data

            raise ValueError("Katalog biçimi hatalı.")

        except Exception as error:
            messagebox.showerror("Hata", f"Katalog okunamadı:\n{error}")
            return None

    def add_game(self):
        name = self.title_var.get().strip()
        version = self.version_var.get().strip()
        description = self.description.get("1.0", "end").strip()
        download_url = self.download_var.get().strip()
        cover_url = self.cover_url_var.get().strip()

        if not name:
            messagebox.showwarning("Eksik bilgi", "Oyun adını yaz.")
            return

        if not download_url or not self.valid_url(download_url):
            messagebox.showwarning(
                "Bağlantı hatası",
                "Geçerli bir HTTPS indirme bağlantısı gir."
            )
            return

        if cover_url and not self.valid_url(cover_url):
            messagebox.showwarning(
                "Bağlantı hatası",
                "Kapak bağlantısı HTTPS olmalı."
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

        game = {
            "title": name,
            "version": version or "1.0",
            "description": description,
            "url": download_url,
            "cover": cover_url
        }

        catalog["games"].append(game)

        try:
            with open(CATALOG, "w", encoding="utf-8") as file:
                json.dump(
                    catalog, file,
                    ensure_ascii=False,
                    indent=4
                )

            messagebox.showinfo(
                "Başarılı",
                "Oyun catalog.json dosyasına eklendi!\n\n"
                "Şimdi güncellenen catalog.json dosyasını "
                "Musti Depo klasörüne yüklemelisin."
            )

        except Exception as error:
            messagebox.showerror("Kayıt hatası", str(error))

    def open_catalog(self):
        if not CATALOG.exists():
            messagebox.showinfo(
                "Bilgi",
                "Henüz catalog.json oluşturulmamış."
            )
            return

        import os
        os.startfile(str(CATALOG))


if __name__ == "__main__":
    root = tk.Tk()
    app = MustiGameManager(root)
    root.mainloop()
      
