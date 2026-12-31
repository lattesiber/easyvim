<p align="center">
  <img src="images/banner.png" alt="EasyVim banner" width="900">
</p>

<p align="center">
  <b>A tiny, beginner-friendly terminal text editor for Windows.</b>
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-green.svg">
  <img alt="Platform: Windows" src="https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6">
  <img alt="Python: 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="Dependencies: none" src="https://img.shields.io/badge/Dependencies-none-lightgrey">
  <img alt="Single file" src="https://img.shields.io/badge/Single%20file-easyvim.py-orange">
</p>

<p align="center">
  <a href="#english">English</a> · <a href="#turkce">Türkçe</a>
</p>

---

## English

### What is EasyVim?

**EasyVim** is a small, single-file terminal text editor for **Windows 10/11**. It is built for beginners: you can use familiar `Ctrl+S`, `Ctrl+Z`, `Ctrl+F` shortcuts right away, while still having classic Vim keys (`i`, `dd`, `:wq`, `/search`, etc.) available when you want to learn them.

- **Zero dependencies:** Python standard library only (no pip packages).
- **No admin rights needed.**
- **Single file:** just `easyvim.py`.
- **Beginner-friendly UI:** line numbers, status bar, visible mode badge (`NORMAL` / `INSERT` / `COMMAND`), and a context-aware key/help bar at the bottom.
- **Safe editing:** undo, unsaved-change warning on quit, UTF-8 file I/O, CRLF/LF handling.
- **Windows-friendly:** Win32 console ANSI/UTF-8 setup and clipboard support.

### How to use

Run EasyVim in **Windows Terminal** or **PowerShell** (recommended for full color, UTF-8, and clipboard support):

```powershell
python easyvim.py <file>
```

Examples:

```powershell
python easyvim.py notes.txt   # open or create notes.txt
python easyvim.py             # start with an unnamed buffer, then Ctrl+S to save
```

Press `?` or `F1` inside the editor to open the built-in help.

#### Quick keymap

| Mode | Keys | Action |
| --- | --- | --- |
| Easy (both) | `Ctrl+S` / `Ctrl+Q` | Save / Quit (warns on unsaved changes) |
| Easy (both) | `Ctrl+Z` / `Ctrl+F` | Undo / Search (live highlighting) |
| Easy (both) | `Ctrl+O` | Open a file |
| Easy (both) | `Ctrl+A` / `Ctrl+E` | Line start / Line end |
| Normal | `Ctrl+C` / `Ctrl+X` / `Ctrl+V` | Copy / Cut / Paste line (Windows clipboard) |
| Insert | `Ctrl+V` | Paste clipboard text at cursor |
| Normal | `i` / `a` / `o` or `Enter` | Insert / Append / New line below |
| Normal | Arrow keys / `h j k l` | Move cursor |
| Normal | `g` / `G`, `Home` / `End`, `PgUp` / `PgDn` | Top / Bottom, line edges, page scroll |
| Normal | `dd` / `yy` / `p` | Delete / Yank / Paste line |
| Normal | `u` / `s` / `q` / `n` | Undo / Save / Quit / Next match |
| Normal | `:` / `/` | Command bar / Search |
| Insert | `Esc` / `Tab` / `Backspace` | Normal mode / 4 spaces / Delete left |
| Command | `:w` `:q` `:wq` `:q!` `:help` | Save / Quit / Save & quit / Force quit / Help |

### Build (PyInstaller)

To build a standalone Windows `.exe` (console mode), run this from a clean shell:

```powershell
python -m pip install --upgrade --force-reinstall pyinstaller pyinstaller-hooks-contrib
cd E:\EasyVim
python -m PyInstaller --noconfirm --clean --onefile --console --name EasyVim --icon ".\images\icon.ico" ".\easyvim.py"
```

Output:

```text
E:\EasyVim\dist\EasyVim.exe
```

> Note: Use `--console` (not `--windowed`) because EasyVim is a terminal/TUI app. If PyInstaller fails with a hook/import error like `is_py315`, reinstall `pyinstaller` and `pyinstaller-hooks-contrib` as shown above.

---

## Turkce

### EasyVim nedir?

**EasyVim**, **Windows 10/11** için küçük ve tek dosyalık bir terminal metin editörüdür. Yeni başlayanlar için tasarlandı: `Ctrl+S`, `Ctrl+Z`, `Ctrl+F` gibi bildiğin kısayolları hemen kullanabilirsin; istersen klasik Vim tuşlarını (`i`, `dd`, `:wq`, `/arama` vb.) da aynı şekilde kullanarak öğrenebilirsin.

- **Sıfır bağımlılık:** Sadece Python standart kütüphanesi (pip paketi yok).
- **Yönetici hakkı gerekmez.**
- **Tek dosya:** sadece `easyvim.py`.
- **Başlangıç dostu arayüz:** satır numaraları, durum çubuğu, görünür mod etiketi (`NORMAL` / `INSERT` / `COMMAND`) ve altta duruma göre değişen kısayol yardımı.
- **Güvenli düzenleme:** geri alma (undo), kaydedilmemiş değişiklik uyarısı, UTF-8 dosya okuma/yazma, CRLF/LF desteği.
- **Windows uyumlu:** Win32 konsol ANSI/UTF-8 ayarı ve pano (clipboard) desteği.

### Nasıl kullanılır?

EasyVim’i **Windows Terminal** veya **PowerShell** içinde çalıştır (renk, UTF-8 ve pano desteği için önerilir):

```powershell
python easyvim.py <dosya>
```

Örnekler:

```powershell
python easyvim.py notlar.txt   # notlar.txt dosyasını açar veya oluşturur
python easyvim.py              # boş buffer açar, kaydetmek için Ctrl+S
```

Editör içindeyken `?` veya `F1` tuşuna basarak yerleşik yardımı açabilirsin.

#### Hızlı kısayollar

| Mod | Tuşlar | İşlem |
| --- | --- | --- |
| Kolay (her mod) | `Ctrl+S` / `Ctrl+Q` | Kaydet / Çık (kaydedilmemiş değişiklikte uyarır) |
| Kolay (her mod) | `Ctrl+Z` / `Ctrl+F` | Geri al / Ara (canlı vurgulama) |
| Kolay (her mod) | `Ctrl+O` | Dosya aç |
| Kolay (her mod) | `Ctrl+A` / `Ctrl+E` | Satır başı / Satır sonu |
| Normal | `Ctrl+C` / `Ctrl+X` / `Ctrl+V` | Satırı kopyala / kes / yapıştır (Windows panosu) |
| Insert | `Ctrl+V` | Panodaki metni imlece yapıştır |
| Normal | `i` / `a` / `o` veya `Enter` | Ekleme / Sonuna ekle / Alt satır aç |
| Normal | Yön tuşları / `h j k l` | İmleci hareket ettir |
| Normal | `g` / `G`, `Home` / `End`, `PgUp` / `PgDn` | Dosya başı/sonu, satır ucu, sayfa kaydırma |
| Normal | `dd` / `yy` / `p` | Satır sil / kopyala / yapıştır |
| Normal | `u` / `s` / `q` / `n` | Geri al / Kaydet / Çık / Sonraki eşleşme |
| Normal | `:` / `/` | Komut çubuğu / Arama |
| Insert | `Esc` / `Tab` / `Backspace` | Normal moda dön / 4 boşluk / Soldan sil |
| Komut | `:w` `:q` `:wq` `:q!` `:help` | Kaydet / Çık / Kaydet-çık / Zorla çık / Yardım |

### Derleme (PyInstaller)

Tek dosya Windows `.exe` üretmek için (konsol modu) şu komutları çalıştır:

```powershell
python -m pip install --upgrade --force-reinstall pyinstaller pyinstaller-hooks-contrib
cd E:\EasyVim
python -m PyInstaller --noconfirm --clean --onefile --console --name EasyVim --icon ".\images\icon.ico" ".\easyvim.py"
```

Çıktı:

```text
E:\EasyVim\dist\EasyVim.exe
```

> Not: EasyVim bir terminal/TUI uygulaması olduğu için `--console` kullanılmalı (`--windowed` değil). PyInstaller `is_py315` gibi bir hook/import hatası verirse, yukarıdaki gibi `pyinstaller` ve `pyinstaller-hooks-contrib` paketlerini yeniden kur.

---

## License

MIT License. See [LICENSE](LICENSE).

