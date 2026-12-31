"""EasyVim - a tiny, beginner-friendly terminal text editor for Windows 10/11.

Zero third-party dependencies: Python standard library only.
Run with: python easyvim.py [file]

Beginner-friendly Ctrl shortcuts (Ctrl+S/Q/Z/F/O/C/X/V/A/E) work alongside
classic Vim keys, so you can start with what you already know and learn gradually.
"""

from __future__ import annotations

import ctypes
import os
import re
import sys
import unicodedata
from dataclasses import dataclass

# Optional on non-Windows platforms; Windows uses msvcrt.getwch() for UTF-8 input.
try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX fallback
    msvcrt = None


# --------------------------------------------------------------------------- #
# Theme (LazyVim-inspired muted dark palette using 256-color ANSI codes)
# --------------------------------------------------------------------------- #
class Style:
    RESET = "\x1b[0m"
    HIDE_CURSOR = "\x1b[?25l"
    SHOW_CURSOR = "\x1b[?25h"
    HOME = "\x1b[H"
    CLEAR_TO_END = "\x1b[J"

    TEXT = "\x1b[38;5;250m"
    GUTTER = "\x1b[38;5;240m"
    GUTTER_ACTIVE = "\x1b[38;5;110m"
    SEP = "\x1b[38;5;238m"
    TILDE = "\x1b[38;5;239m"
    EDGE = "\x1b[38;5;111m"

    BAR_BG = "\x1b[48;5;236m"
    BAR_FG = "\x1b[38;5;250m"
    BAR_DIM = "\x1b[38;5;244m"
    KEY = "\x1b[38;5;150m"
    WARN = "\x1b[38;5;214m"
    ERROR = "\x1b[38;5;203m"

    BADGE_NORMAL = "\x1b[48;5;64m\x1b[38;5;255m"
    BADGE_INSERT = "\x1b[48;5;33m\x1b[38;5;255m"
    BADGE_COMMAND = "\x1b[48;5;178m\x1b[38;5;233m"

    CURSOR_NORMAL = "\x1b[7m\x1b[38;5;230m"
    CURSOR_INSERT = "\x1b[4m\x1b[38;5;117m"
    SEARCH_HL = "\x1b[48;5;238m\x1b[38;5;222m"


def _console_api():
    """Set pointer-safe Win32 signatures (default c_int truncates 64-bit handles)."""
    import ctypes.wintypes as wt

    k = ctypes.windll.kernel32
    k.GetStdHandle.argtypes, k.GetStdHandle.restype = [wt.DWORD], wt.HANDLE
    k.GetConsoleMode.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
    k.GetConsoleMode.restype = wt.BOOL
    k.SetConsoleMode.argtypes, k.SetConsoleMode.restype = [wt.HANDLE, wt.DWORD], wt.BOOL
    k.SetConsoleCP.argtypes, k.SetConsoleCP.restype = [wt.UINT], wt.BOOL
    k.SetConsoleOutputCP.argtypes, k.SetConsoleOutputCP.restype = [wt.UINT], wt.BOOL
    return k


def enable_windows_ansi() -> None:
    """Turn on virtual terminal processing and UTF-8 console code pages."""
    if os.name != "nt":
        return
    try:
        kernel32 = _console_api()
        handle = kernel32.GetStdHandle(0xFFFFFFF5)  # STD_OUTPUT_HANDLE (-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # VT processing
        kernel32.SetConsoleCP(65001)
        kernel32.SetConsoleOutputCP(65001)
    except Exception:
        pass  # Older consoles still work with plain text.
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


class Clipboard:
    """Tiny Win32 clipboard helper (standard library only, no admin rights)."""

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    _ready = False

    @classmethod
    def _api(cls):
        if not cls._ready:
            import ctypes.wintypes as wt

            user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
            user32.OpenClipboard.argtypes, user32.OpenClipboard.restype = [wt.HWND], wt.BOOL
            user32.CloseClipboard.argtypes, user32.CloseClipboard.restype = [], wt.BOOL
            user32.EmptyClipboard.argtypes, user32.EmptyClipboard.restype = [], wt.BOOL
            user32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
            user32.IsClipboardFormatAvailable.restype = wt.BOOL
            user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [wt.UINT], wt.HANDLE
            user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
            user32.SetClipboardData.restype = wt.HANDLE
            kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
            kernel32.GlobalAlloc.restype = wt.HGLOBAL
            kernel32.GlobalFree.argtypes, kernel32.GlobalFree.restype = [wt.HGLOBAL], wt.HGLOBAL
            kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [wt.HGLOBAL], wt.LPVOID
            kernel32.GlobalUnlock.argtypes, kernel32.GlobalUnlock.restype = [wt.HGLOBAL], wt.BOOL
            cls._ready = True
        return ctypes.windll.user32, ctypes.windll.kernel32

    @classmethod
    def get_text(cls) -> str:
        if os.name != "nt":
            return ""
        try:
            user32, kernel32 = cls._api()
            if not user32.OpenClipboard(None):
                return ""
            try:
                if not user32.IsClipboardFormatAvailable(cls.CF_UNICODETEXT):
                    return ""
                handle = user32.GetClipboardData(cls.CF_UNICODETEXT)
                ptr = kernel32.GlobalLock(handle)
                if not ptr:
                    return ""
                try:
                    return ctypes.wstring_at(ptr)
                finally:
                    kernel32.GlobalUnlock(handle)
            finally:
                user32.CloseClipboard()
        except Exception:
            return ""

    @classmethod
    def set_text(cls, text: str) -> bool:
        if os.name != "nt":
            return False
        try:
            user32, kernel32 = cls._api()
            data = text.encode("utf-16-le") + b"\x00\x00"
            if not user32.OpenClipboard(None):
                return False
            try:
                if not user32.EmptyClipboard():
                    return False
                handle = kernel32.GlobalAlloc(cls.GMEM_MOVEABLE, len(data))
                if not handle:
                    return False
                ptr = kernel32.GlobalLock(handle)
                if not ptr:
                    kernel32.GlobalFree(handle)
                    return False
                try:
                    ctypes.memmove(ptr, data, len(data))
                finally:
                    kernel32.GlobalUnlock(handle)
                if not user32.SetClipboardData(cls.CF_UNICODETEXT, handle):
                    kernel32.GlobalFree(handle)
                    return False
                return True
            finally:
                user32.CloseClipboard()
        except Exception:
            return False


# --------------------------------------------------------------------------- #
# Display-width helpers: one entry per terminal column, tabs & wide chars safe
# --------------------------------------------------------------------------- #
def char_width(ch: str) -> int:
    """Return 0, 1, or 2 terminal columns for a Unicode character."""
    if unicodedata.combining(ch):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


ANSI_RE = re.compile(r"(\x1b\[[0-9;?]*[ -/]*[@-~])")


def text_width(text: str) -> int:
    """Visible width of text, ignoring ANSI escape sequences."""
    return sum(char_width(ch) for ch in ANSI_RE.sub("", text))


_ASCII_GLYPHS = {"│": "|", "‹": "<", "›": ">"}


def glyph(ch: str) -> str:
    """Use Unicode box glyphs only when the active console encoding supports them."""
    try:
        ch.encode(sys.stdout.encoding or "utf-8")
        return ch
    except (UnicodeError, LookupError):
        return _ASCII_GLYPHS.get(ch, "?")


def line_cells(line: str, tabstop: int = 4) -> list[str]:
    """Expand a line into single-column cells; wide chars use a trailing ''."""
    cells: list[str] = []
    col = 0
    for ch in line:
        if ch == "\t":
            width = tabstop - (col % tabstop)
            cells.extend([" "] * width)
            col += width
            continue
        width = char_width(ch)
        if width == 0:
            if cells:
                cells[-1] += ch  # attach combining marks to the base cell
            continue
        cells.append(ch)
        if width == 2:
            cells.append("")
        col += width
    return cells


def screen_col(line: str, char_idx: int, tabstop: int = 4) -> int:
    """Visual column of a character index (0-based)."""
    col = 0
    for ch in line[:char_idx]:
        col += tabstop - (col % tabstop) if ch == "\t" else char_width(ch)
    return col


def col_from_screen(line: str, target: int, tabstop: int = 4) -> int:
    """Character index nearest to a desired visual column."""
    col = 0
    for idx, ch in enumerate(line):
        if col >= target:
            return idx
        col += tabstop - (col % tabstop) if ch == "\t" else char_width(ch)
    return len(line)


def truncate_text(text: str, limit: int) -> str:
    """Trim text to a visual column limit, keeping ANSI codes and wide chars intact."""
    if limit <= 0:
        return ""
    if text_width(text) <= limit:
        return text
    out: list[str] = []
    used = 0
    cut = False
    for token in ANSI_RE.split(text):
        if not token:
            continue
        if ANSI_RE.fullmatch(token):
            if not cut:
                out.append(token)  # never split an escape sequence
            continue
        for ch in token:
            width = char_width(ch)
            if used + width > limit:
                cut = True
                break
            out.append(ch)
            used += width
        if cut:
            break
    if cut:
        out.append(Style.RESET)
    return "".join(out)


# --------------------------------------------------------------------------- #
# Key reading (isolated so input handling stays easy to read and test)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Key:
    kind: str  # "char", "special", or "control"
    value: str  # character for "char", key name for "special"/"control"


SPECIAL_KEYS = {
    "H": "UP", "P": "DOWN", "K": "LEFT", "M": "RIGHT",  # extended (\xe0)
    "G": "HOME", "O": "END", "I": "PGUP", "Q": "PGDN", "R": "INSERT", "S": "DELETE",
    ";": "F1", "<": "F2", "=": "F3", ">": "F4", "?": "F5",  # normal (\x00)
    "@": "F6", "A": "F7", "B": "F8", "C": "F9", "D": "F10",
    "w": "CTRL_BACKSPACE",
}

POSIX_SPECIAL = {
    b"[A": "H", b"[B": "P", b"[C": "M", b"[D": "K",
    b"[H": "G", b"[F": "O", b"[5~": "I", b"[6~": "Q",
    b"[2~": "R", b"[3~": "S", b"OH": "G", b"OF": "O",
}

CONTROL_KEYS = {
    "\x00": "NUL", "\x08": "BACKSPACE",
    "\x09": "TAB", "\x0d": "ENTER", "\x1b": "ESC", "\x7f": "BACKSPACE",
}


class ConsoleInputError(Exception):
    """Raised when no interactive console input handle is available."""


class KeyReader:
    """Reads one key at a time from the Windows console (UTF-8 aware)."""

    def read_key(self) -> Key:
        raw = self._read_wchar()
        if raw == "\x00" or raw == "\xe0":
            nxt = self._read_wchar()
            name = SPECIAL_KEYS.get(nxt, "UNKNOWN")
            if raw == "\x00" and nxt in ("\x00", "\xe0"):
                return Key("special", "UNKNOWN")
            return Key("special", name)
        if raw == "\x1a" and not sys.stdin.isatty():
            raise EOFError("End of input")
        if raw in CONTROL_KEYS:
            return Key("special", CONTROL_KEYS[raw])
        if "\ud800" <= raw <= "\udbff":  # UTF-16 surrogate pair (emoji, etc.)
            low = self._read_wchar()
            try:
                combined = (raw + low).encode("utf-16", "surrogatepass").decode("utf-16")
                return Key("char", combined)
            except UnicodeError:
                return Key("char", raw)
        if "\udc00" <= raw <= "\udfff":
            return Key("special", "UNKNOWN")
        if len(raw) == 1 and ord(raw) < 32:
            return Key("control", f"CTRL_{chr(ord(raw) + 64)}")
        return Key("char", raw)

    def _read_wchar(self) -> str:
        if msvcrt is not None:
            try:
                ch = msvcrt.getwch()
            except OSError as exc:
                raise ConsoleInputError(
                    "No interactive console - run EasyVim in PowerShell or Windows Terminal"
                ) from exc
            if ch == "":
                raise EOFError("Console input closed")
            return ch
        return self._read_posix()

    @staticmethod
    def _read_posix() -> str:  # pragma: no cover - POSIX fallback
        import termios
        import tty

        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            data = sys.stdin.buffer.read(1)
            if not data:
                return "\x1b"
            if data == b"\x1b":
                import select

                seq = b""
                while select.select([sys.stdin], [], [], 0.02)[0]:
                    seq += sys.stdin.buffer.read(1)
                if seq in POSIX_SPECIAL:
                    return "\xe0" + POSIX_SPECIAL[seq]
                return "\x1b"
            return data.decode("utf-8", "replace")
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)


# --------------------------------------------------------------------------- #
# Document: text buffer, UTF-8 file I/O, undo snapshots, yank register
# --------------------------------------------------------------------------- #
@dataclass
class Cursor:
    row: int = 0
    col: int = 0  # character index within the line


class Document:
    MAX_UNDO = 200

    def __init__(self, path: str | None = None) -> None:
        self.path = path
        self.lines: list[str] = [""]
        self.modified = False
        self.eol = "\r\n" if os.name == "nt" else "\n"
        self.ends_with_newline = True
        self.undo_stack: list[tuple[list[str], Cursor, bool]] = []
        self.yank: list[str] = []
        self.load_error: str | None = None
        if path:
            self.load(path)

    @property
    def filename(self) -> str:
        return os.path.basename(self.path) if self.path else "[No Name]"

    def load(self, path: str) -> str | None:
        """Load a UTF-8 file. Returns an error message on failure."""
        try:
            with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
                content = fh.read()
        except FileNotFoundError:
            # A new filename is normal: start an empty buffer and create it on save.
            self.load_error = None
            self.path = path
            self.eol = "\r\n" if os.name == "nt" else "\n"
            self.ends_with_newline = True
            self.lines = [""]
            self.modified = False
            self.undo_stack.clear()
            return None
        except OSError as exc:
            self.load_error = f"Cannot open {path}: {exc.strerror or exc}"
            return self.load_error
        self.load_error = None
        self.path = path
        self.eol = "\r\n" if "\r\n" in content else "\n"
        self.ends_with_newline = content.endswith(("\n", "\r"))
        self.lines = content.splitlines() or [""]
        self.modified = False
        self.undo_stack.clear()
        return None

    def save(self, path: str | None = None) -> str | None:
        """Write the buffer as UTF-8. Returns an error message on failure."""
        target = path or self.path
        if not target:
            return "No filename (use Ctrl+S or :w <name>)"
        try:
            text = self.eol.join(self.lines)
            if self.ends_with_newline:
                text += self.eol
            with open(target, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
        except OSError as exc:
            return f"Cannot save {target}: {exc.strerror or exc}"
        self.path = target
        self.modified = False
        return None

    def push_undo(self, cursor: Cursor) -> None:
        self.undo_stack.append((list(self.lines), Cursor(cursor.row, cursor.col), self.modified))
        if len(self.undo_stack) > self.MAX_UNDO:
            self.undo_stack.pop(0)

    def undo(self) -> Cursor | None:
        if not self.undo_stack:
            return None
        lines, cursor, modified = self.undo_stack.pop()
        self.lines = lines
        self.modified = modified
        return cursor


# --------------------------------------------------------------------------- #
# EasyVim: editor state, key handling, and rendering
# --------------------------------------------------------------------------- #
class EasyVim:
    HELP_LINES = [
        "EASY KEYS (Windows-friendly shortcuts)",
        "  Ctrl+S Save    Ctrl+Q Quit     Ctrl+Z Undo",
        "  Ctrl+F Find    Ctrl+O Open     Ctrl+A/E Line ends",
        "  Ctrl+C Copy line  Ctrl+X Cut line  Ctrl+V Paste",
        "  Enter New line  Space/Backspace Left/Right",
        "  Delete Del char  Insert Toggle  ? / F1 Help",
        "VIM KEYS",
        "  i / a / o        Insert / Append / New line",
        "  h j k l / Arrows Move      g / G  Top / Bottom",
        "  Home / End       Line start / end",
        "  PgUp / PgDn      Page up / down",
        "  dd / yy / p      Delete / Yank / Paste line",
        "  u / s / q        Undo / Save / Quit",
        "  : / / / n        Command / Search / Next match",
        "INSERT MODE",
        "  ESC              Return to Normal",
        "  Tab / Backspace  4 spaces / Delete left",
        "COMMAND BAR",
        "  :w  :q  :wq  :q!  Save / Quit / Save+Quit / Force",
        "  :help  /text      Help / Case-insensitive search",
    ]

    def __init__(self, path: str | None = None, key_reader: KeyReader | None = None, out=None):
        self.doc = Document(path)
        self.cursor = Cursor()
        self.mode = "NORMAL"  # NORMAL, INSERT, COMMAND
        self.pending = ""     # waiting for the second key of dd / yy
        self.command_kind: str | None = None  # "command", "search", "saveas", "open"
        self.command = ""
        self.confirm = False
        self.help_open = False
        self.help_scroll = 0
        self.scroll_x = 0
        self.scroll_y = 0
        self.goal_col = 0  # sticky visual column for j/k movement
        self._undo_group: tuple[int, int] | None = None  # coalesces typing bursts
        self._saved_search = ""
        if path and self.doc.load_error:
            self.message = self.doc.load_error
            self.message_kind = "error"
        elif path and not os.path.exists(path):
            self.message = f"New file: {self.doc.filename} (Ctrl+S to save)"
            self.message_kind = "info"
        elif path:
            self.message = f"Editing {self.doc.filename}"
            self.message_kind = "info"
        else:
            self.message = "Welcome! ? for help, i or Enter to type"
            self.message_kind = "info"
        self.last_search = ""
        self.running = True
        self.keys = key_reader or KeyReader()
        self.out = out or sys.stdout
        self.size = (80, 24)

    # --- terminal & main loop --------------------------------------------- #
    def setup_terminal(self) -> None:
        enable_windows_ansi()
        if hasattr(self.out, "isatty") and not self.out.isatty():
            return
        try:
            self.out.write(Style.HIDE_CURSOR + Style.HOME + Style.CLEAR_TO_END)
            self.out.flush()
        except (OSError, UnicodeError):
            pass

    def restore_terminal(self) -> None:
        try:
            self.out.write(f"{Style.RESET}{Style.SHOW_CURSOR}\r\n")
            self.out.flush()
        except Exception:
            pass

    def run(self) -> None:
        self.setup_terminal()
        self.render()  # draw the full UI immediately, before waiting for a key
        try:
            while self.running:
                try:
                    key = self.keys.read_key()
                except KeyboardInterrupt:
                    self.set_message("Use Ctrl+Q or q to quit", "warn")
                    key = Key("special", "UNKNOWN")
                self.handle_key(key)
                self.render()
        except (ConsoleInputError, EOFError, OSError) as exc:
            self.set_message(str(exc), "error")
            self.render()
        finally:
            self.restore_terminal()

    def set_message(self, text: str, kind: str = "info") -> None:
        self.message = text
        self.message_kind = kind

    def _break_undo(self) -> None:
        """End a continuous typing burst so undo works one logical edit at a time."""
        self._undo_group = None

    # --- key dispatch ------------------------------------------------------ #
    def handle_key(self, key: Key) -> None:
        if key.kind == "control" or key.value == "CTRL_C":
            self.handle_control(key.value if key.kind == "control" else "CTRL_C")
            return
        if self.confirm:
            self.handle_confirm(key)
            return
        if self.command_kind:
            self.handle_command(key)
            return
        if self.help_open:
            self.handle_help(key)
            return
        if self.mode == "INSERT":
            self.handle_insert(key)
        else:
            self.handle_normal(key)

    def handle_control(self, name: str) -> None:
        """Familiar Windows Ctrl shortcuts, available in both editing modes."""
        self.pending = ""
        if name == "CTRL_C" and (self.confirm or self.command_kind or self.help_open):
            self.cancel_overlay()
            return
        if self.confirm or self.command_kind or self.help_open:
            self.set_message("Finish prompt first (ESC to cancel)", "warn")
            return
        if name == "CTRL_S":
            self.save()
        elif name == "CTRL_Q":
            self.quit()
        elif name == "CTRL_Z":
            self.undo()
        elif name == "CTRL_F":
            self.open_command("/")
        elif name == "CTRL_O":
            self.open_file_prompt()
        elif name == "CTRL_A":
            self.move_to(self.cursor.row, 0)
        elif name == "CTRL_E":
            self.move_to(self.cursor.row, len(self.doc.lines[self.cursor.row]))
        elif name == "CTRL_C":
            self.copy_line()
        elif name == "CTRL_X":
            if self.mode == "NORMAL":
                self.cut_line()
            else:
                self.set_message("Press ESC then Ctrl+X to cut a line", "warn")
        elif name == "CTRL_V":
            if self.mode == "NORMAL":
                self.paste_clipboard_lines()
            else:
                self.paste_clipboard_text()
        elif name == "CTRL_K":
            if self.mode == "NORMAL":
                self.delete_line()
            else:
                self.set_message("Press ESC then Ctrl+K to delete a line", "warn")
        else:
            self.set_message(f"Unknown shortcut {name} - press ? for help", "warn")

    def cancel_overlay(self) -> None:
        if self.confirm:
            self.confirm = False
            self.set_message("Quit cancelled", "warn")
        elif self.command_kind:
            self.cancel_command("Cancelled", restore_search=True)
        elif self.help_open:
            self.close_help()

    def close_help(self) -> None:
        self.help_open = False
        self.help_scroll = 0
        self.set_message("Help closed")

    def open_help(self) -> None:
        self.help_open = True
        self.help_scroll = 0
        self.set_message("Help: Up/Down scroll, ESC or q to close")

    def _help_body_rows(self) -> int:
        """Number of help lines visible inside the overlay box."""
        box_w = min(self.size[0] - 2, 60)
        box_h = min(self.text_rows() - 2, len(self.HELP_LINES) + 3)
        return box_h - 2 if box_w >= 20 and box_h >= 4 else 0

    def handle_help(self, key: Key) -> None:
        max_scroll = max(0, len(self.HELP_LINES) - self._help_body_rows())
        if key.kind == "char" and key.value.lower() in ("q", "?", " "):
            self.close_help()
        elif key.value in ("ESC", "ENTER"):
            self.close_help()
        elif key.value in ("DOWN", "PGDN", "j"):
            step = 5 if key.value == "PGDN" else 1
            self.help_scroll = min(max_scroll, self.help_scroll + step)
        elif key.value in ("UP", "PGUP", "k"):
            step = 5 if key.value == "PGUP" else 1
            self.help_scroll = min(max_scroll, max(0, self.help_scroll - step))

    def handle_normal(self, key: Key) -> None:
        if key.kind == "char":
            ch = key.value
            if self.pending:
                pending = self.pending
                self.pending = ""
                if (pending == "d" and ch == "d") or (pending == "y" and ch == "y"):
                    self.delete_line() if pending == "d" else self.yank_line()
                    return
                self.set_message(f"{pending}{pending} cancelled", "warn")
                return  # do not also execute the mismatched key
            self.normal_command(ch)
            return
        if self.pending and key.value != "UNKNOWN":
            self.pending = ""
        if key.value == "ENTER":
            self.normal_command("o")
        elif key.value == "BACKSPACE":
            self.move(0, -1)
        elif key.value == "DELETE":
            self.delete_char()
        elif key.value == "INSERT":
            self.mode = "INSERT"
            self._break_undo()
            self.set_message("Insert mode")
        else:
            self.special_move(key.value)

    def normal_command(self, ch: str) -> None:
        if ch == "i":
            self.mode = "INSERT"
            self._break_undo()
            self.set_message("Insert mode")
        elif ch == "a":
            self.mode = "INSERT"
            self._break_undo()
            line = self.doc.lines[self.cursor.row]
            self.cursor.col = min(len(line), self.cursor.col + 1)
            self.sync_goal()
            self.set_message("Append mode")
        elif ch == "o":
            self._break_undo()
            self.doc.push_undo(self.cursor)
            self.cursor.row += 1
            self.cursor.col = 0
            self.doc.lines.insert(self.cursor.row, "")
            self.doc.modified = True
            self.mode = "INSERT"
            self.sync_goal()
            self.set_message("New line")
        elif ch == " ":
            self.move(0, 1)
        elif ch == "x":
            self.delete_char()
        elif ch == "?":
            self.open_help()
        elif ch == "h":
            self.move(0, -1)
        elif ch == "l":
            self.move(0, 1)
        elif ch == "j":
            self.move(1, 0)
        elif ch == "k":
            self.move(-1, 0)
        elif ch == "g":
            self.move_to(0, 0)
            self.set_message("Top of file")
        elif ch == "G":
            self.move_to(len(self.doc.lines) - 1, 0)
            self.set_message("Bottom of file")
        elif ch in ("d", "y"):
            self.pending = ch
            self.set_message(f"{ch.upper()} pressed - press {ch} again ({ch}{ch})")
        elif ch == "p":
            self.paste_line()
        elif ch == "u":
            self.undo()
        elif ch == "s":
            self.save()
        elif ch == "q":
            self.quit()
        elif ch == "n":
            self.search_next()
        elif ch == ":":
            self.open_command(":")
        elif ch == "/":
            self.open_command("/")
        else:
            self.set_message(f"Unknown key '{ch}' - press ? for help", "warn")

    def handle_insert(self, key: Key) -> None:
        if key.kind == "char":
            self.insert_text(key.value)
            return
        name = key.value
        if name in ("ESC", "INSERT"):
            self.mode = "NORMAL"
            self._break_undo()
            line = self.doc.lines[self.cursor.row]
            self.cursor.col = min(self.cursor.col, max(0, len(line) - 1))
            self.sync_goal()
            self.set_message("Normal mode")
        elif name == "ENTER":
            self.insert_newline()
        elif name == "BACKSPACE":
            self.backspace()
        elif name == "CTRL_BACKSPACE":
            self.delete_word_back()
        elif name == "DELETE":
            self.delete_forward()
        elif name == "TAB":
            self.insert_text("    ")
        elif name == "F1":
            self.open_help()
        else:
            self.special_move(name)

    def special_move(self, name: str) -> None:
        """Movement shared by NORMAL and INSERT modes."""
        if name == "UP":
            self.move(-1, 0)
        elif name == "DOWN":
            self.move(1, 0)
        elif name == "LEFT":
            self.move(0, -1)
        elif name == "RIGHT":
            self.move(0, 1)
        elif name == "HOME":
            self.move_to(self.cursor.row, 0)
        elif name == "END":
            self.move_to(self.cursor.row, len(self.doc.lines[self.cursor.row]))
        elif name == "PGUP":
            self.move_to(max(0, self.cursor.row - max(1, self.text_rows() - 1)), self.cursor.col)
        elif name == "PGDN":
            self.move_to(min(len(self.doc.lines) - 1, self.cursor.row + max(1, self.text_rows() - 1)), self.cursor.col)
        elif name == "F1":
            self.open_help()

    def handle_command(self, key: Key) -> None:
        if key.kind == "char":
            if len(self.command) < 200:
                self.command += key.value
            if self.command_kind == "search":
                self.last_search = self.command  # live match highlighting
        elif key.value in ("BACKSPACE", "CTRL_BACKSPACE"):
            self.command = self.command[:-1]
            if self.command_kind == "search":
                self.last_search = self.command
        elif key.value == "ESC":
            self.cancel_command("Cancelled", restore_search=True)
        elif key.value == "ENTER":
            self.submit_command()
        elif key.value == "F1":
            self.cancel_command("", restore_search=True)
            self.open_help()

    def handle_confirm(self, key: Key) -> None:
        if key.kind == "char":
            ch = key.value.lower()
            if ch == "y":
                err = self.doc.save()
                self.confirm = False
                if err:
                    self.set_message(err, "error")
                else:
                    self.running = False
                    self.set_message("Saved and quit")
            elif ch == "n":
                self.confirm = False
                self.running = False
            else:
                self.confirm = False
                self.set_message("Quit cancelled", "warn")
        elif key.value in ("ESC", "ENTER"):
            self.confirm = False
            self.set_message("Quit cancelled", "warn")

    # --- cursor & scrolling ------------------------------------------------ #
    def text_rows(self) -> int:
        # 3 bottom rows reserved: statusline + 2 help/command lines.
        return max(1, self.size[1] - 3)

    def text_columns(self) -> int:
        num_width = max(3, len(str(len(self.doc.lines))))
        return max(10, self.size[0] - (num_width + 3))

    def sync_goal(self) -> None:
        self.goal_col = screen_col(self.doc.lines[self.cursor.row], self.cursor.col)

    def clamp_cursor(self) -> None:
        self.cursor.row = max(0, min(self.cursor.row, len(self.doc.lines) - 1))
        line = self.doc.lines[self.cursor.row]
        self.cursor.col = max(0, min(self.cursor.col, len(line)))

    def move(self, dr: int, dc: int) -> None:
        """Move cursor; vertical moves keep the sticky visual column."""
        self._break_undo()
        if dc:
            self.cursor.col = max(0, min(self.cursor.col + dc, len(self.doc.lines[self.cursor.row])))
            self.sync_goal()
        if dr:
            target_row = max(0, min(self.cursor.row + dr, len(self.doc.lines) - 1))
            self.cursor.row = target_row
            self.cursor.col = col_from_screen(self.doc.lines[target_row], self.goal_col)
            self.clamp_cursor()
        self.ensure_visible()

    def move_to(self, row: int, col: int) -> None:
        self._break_undo()
        self.cursor.row = max(0, min(row, len(self.doc.lines) - 1))
        self.cursor.col = max(0, min(col, len(self.doc.lines[self.cursor.row])))
        self.sync_goal()
        self.ensure_visible()

    def ensure_visible(self) -> None:
        rows, cols = self.text_rows(), self.text_columns()
        if self.cursor.row < self.scroll_y:
            self.scroll_y = self.cursor.row
        elif self.cursor.row >= self.scroll_y + rows:
            self.scroll_y = self.cursor.row - rows + 1
        self.scroll_y = max(0, min(self.scroll_y, max(0, len(self.doc.lines) - rows)))
        cur_x = screen_col(self.doc.lines[self.cursor.row], self.cursor.col)
        if cur_x < self.scroll_x:
            self.scroll_x = cur_x
        elif cur_x >= self.scroll_x + cols:
            self.scroll_x = cur_x - cols + 1
        self.scroll_x = max(0, self.scroll_x)

    # --- editing ----------------------------------------------------------- #
    def insert_text(self, text: str) -> None:
        """Insert text; consecutive typing shares one undo snapshot."""
        row, col = self.cursor.row, self.cursor.col
        if self._undo_group != (row, col):
            self.doc.push_undo(self.cursor)
        line = self.doc.lines[row]
        self.doc.lines[row] = line[:col] + text + line[col:]
        self.cursor.col += len(text)
        self.doc.modified = True
        self.sync_goal()
        self.ensure_visible()
        self._undo_group = (self.cursor.row, self.cursor.col)

    def insert_newline(self) -> None:
        self._break_undo()
        self.doc.push_undo(self.cursor)
        row, col = self.cursor.row, self.cursor.col
        line = self.doc.lines[row]
        self.doc.lines[row] = line[:col]
        self.doc.lines.insert(row + 1, line[col:])
        self.cursor.row, self.cursor.col = row + 1, 0
        self.doc.modified = True
        self.sync_goal()
        self.ensure_visible()

    def backspace(self) -> None:
        self._break_undo()
        row, col = self.cursor.row, self.cursor.col
        if col > 0:
            self.doc.push_undo(self.cursor)
            line = self.doc.lines[row]
            self.doc.lines[row] = line[:col - 1] + line[col:]
            self.cursor.col -= 1
            self.doc.modified = True
        elif row > 0:
            self.doc.push_undo(self.cursor)
            prev = self.doc.lines[row - 1]
            self.cursor.col = len(prev)
            self.doc.lines[row - 1] = prev + self.doc.lines[row]
            self.doc.lines.pop(row)
            self.cursor.row -= 1
            self.doc.modified = True
        self.sync_goal()
        self.ensure_visible()

    def delete_word_back(self) -> None:
        """Delete the word before the cursor (Ctrl+Backspace)."""
        self._break_undo()
        row, col = self.cursor.row, self.cursor.col
        line = self.doc.lines[row]
        start = col
        while start > 0 and line[start - 1].isspace():
            start -= 1
        while start > 0 and not line[start - 1].isspace():
            start -= 1
        if start < col:
            self.doc.push_undo(self.cursor)
            self.doc.lines[row] = line[:start] + line[col:]
            self.cursor.col = start
            self.doc.modified = True
            self.sync_goal()
            self.ensure_visible()

    def delete_forward(self) -> None:
        self._break_undo()
        row, col = self.cursor.row, self.cursor.col
        line = self.doc.lines[row]
        if col < len(line):
            self.doc.push_undo(self.cursor)
            self.doc.lines[row] = line[:col] + line[col + 1:]
            self.doc.modified = True
        elif row < len(self.doc.lines) - 1:
            self.doc.push_undo(self.cursor)
            self.doc.lines[row] = line + self.doc.lines[row + 1]
            self.doc.lines.pop(row + 1)
            self.doc.modified = True
        self.ensure_visible()

    def delete_char(self) -> None:
        """Delete the character under the cursor (Delete / x)."""
        self._break_undo()
        row, col = self.cursor.row, self.cursor.col
        line = self.doc.lines[row]
        if col < len(line):
            self.doc.push_undo(self.cursor)
            self.doc.lines[row] = line[:col] + line[col + 1:]
            self.doc.modified = True
            self.ensure_visible()

    def delete_line(self) -> None:
        self._break_undo()
        self.doc.push_undo(self.cursor)
        self.doc.yank = [self.doc.lines.pop(self.cursor.row)]
        if not self.doc.lines:
            self.doc.lines = [""]
        self.clamp_cursor()
        self.doc.modified = True
        self.sync_goal()
        self.ensure_visible()
        self.set_message("Deleted line")

    def yank_line(self) -> None:
        self.doc.yank = [self.doc.lines[self.cursor.row]]
        self.set_message("Yanked line (Ctrl+C also copies to clipboard)")

    def paste_line(self) -> None:
        if not self.doc.yank:
            self.set_message("Nothing yanked (use yy or Ctrl+C first)", "warn")
            return
        self._break_undo()
        self.doc.push_undo(self.cursor)
        pos = self.cursor.row + 1
        self.doc.lines[pos:pos] = self.doc.yank
        self.cursor.row = pos
        self.cursor.col = 0
        self.doc.modified = True
        self.sync_goal()
        self.ensure_visible()
        self.set_message(f"Pasted {len(self.doc.yank)} line(s)")

    def copy_line(self) -> None:
        """Copy the current line to both the clipboard and the yank register."""
        line = self.doc.lines[self.cursor.row]
        self.doc.yank = [line]
        ok = Clipboard.set_text(line)
        self.set_message("Copied line to clipboard" if ok else "Yanked line (clipboard unavailable)")

    def cut_line(self) -> None:
        ok = Clipboard.set_text(self.doc.lines[self.cursor.row])
        self.delete_line()
        if ok:
            self.set_message("Cut line to clipboard")

    def paste_clipboard_lines(self) -> None:
        """Ctrl+V in Normal mode: paste clipboard lines (or yy/dd register)."""
        text = Clipboard.get_text()
        lines = text.replace("\r\n", "\n").replace("\r", "\n").splitlines() if text else []
        if not lines:
            lines = self.doc.yank
        if not lines:
            self.set_message("Clipboard empty (use Ctrl+C or yy first)", "warn")
            return
        self._break_undo()
        self.doc.push_undo(self.cursor)
        pos = self.cursor.row + 1
        self.doc.lines[pos:pos] = lines
        self.cursor.row, self.cursor.col = pos, 0
        self.doc.modified = True
        self.sync_goal()
        self.ensure_visible()
        self.set_message(f"Pasted {len(lines)} line(s)")

    def paste_clipboard_text(self) -> None:
        """Ctrl+V in Insert mode: paste clipboard text at the cursor."""
        text = Clipboard.get_text().replace("\r\n", "\n").replace("\r", "\n")
        if not text:
            self.set_message("Clipboard is empty (copy with Ctrl+C)", "warn")
            return
        self._break_undo()
        self.doc.push_undo(self.cursor)
        parts = text.split("\n")
        row, col = self.cursor.row, self.cursor.col
        line = self.doc.lines[row]
        if len(parts) == 1:
            self.doc.lines[row] = line[:col] + parts[0] + line[col:]
            self.cursor.col = col + len(parts[0])
        else:
            self.doc.lines[row] = line[:col] + parts[0]
            new_lines = parts[1:-1] + [parts[-1] + line[col:]]
            self.doc.lines[row + 1:row + 1] = new_lines
            self.cursor.row = row + len(parts) - 1
            self.cursor.col = len(parts[-1])
        self.doc.modified = True
        self.sync_goal()
        self.ensure_visible()
        self._break_undo()
        self.set_message(f"Pasted {len(parts)} line(s) from clipboard")

    def undo(self) -> None:
        self._break_undo()
        restored = self.doc.undo()
        if restored is None:
            self.set_message("Nothing to undo", "warn")
            return
        self.cursor = restored
        self.sync_goal()
        self.ensure_visible()
        self.set_message("Undo")

    # --- commands, search, save & quit -------------------------------------- #
    def open_command(self, prefix: str) -> None:
        if prefix == "/":
            self._saved_search = self.last_search
            self.command_kind = "search"
        else:
            self.command_kind = "command"
        self.mode = "COMMAND"
        self.command = ""
        self.set_message("")

    def open_file_prompt(self) -> None:
        if self.doc.modified:
            self.set_message("Unsaved changes - save first (Ctrl+S)", "warn")
            return
        self.mode = "COMMAND"
        self.command_kind = "open"
        self.command = ""
        self.set_message("")

    def cancel_command(self, text: str = "Cancelled", restore_search: bool = False) -> None:
        kind = self.command_kind
        self.command_kind = None
        self.command = ""
        self.mode = "NORMAL"
        if restore_search and kind == "search":
            self.last_search = self._saved_search
        if text:
            self.set_message(text)

    def submit_command(self) -> None:
        kind, raw = self.command_kind or "command", self.command
        self.cancel_command("")
        if kind == "saveas":
            target = raw.strip()
            if not target:
                self.set_message("Save cancelled", "warn")
                return
            err = self.doc.save(target)
            self.set_message(err or f"Saved {self.doc.filename}", "error" if err else "info")
            return
        if kind == "open":
            target = raw.strip()
            if not target:
                self.set_message("Open cancelled", "warn")
                return
            err = self.doc.load(target)
            if err:
                self.set_message(err, "error")
            else:
                self.cursor = Cursor()
                self.scroll_x = self.scroll_y = self.goal_col = 0
                self.last_search = ""
                self._break_undo()
                self.set_message(f"Opened {self.doc.filename}")
            return
        if kind == "search":
            pattern = raw if raw else self.last_search
            if not pattern:
                self.set_message("Enter search text after /", "warn")
                return
            self.last_search = pattern
            self.search_next(pattern)
            return
        cmd = raw.lstrip(":").strip().lower()
        if cmd in ("w", "write"):
            if not self.doc.path:
                self.command_kind = "saveas"
                self.command = ""
                self.mode = "COMMAND"
                self.set_message("Type a filename")
            else:
                err = self.doc.save()
                self.set_message(err or f"Saved {self.doc.filename}", "error" if err else "info")
        elif cmd in ("q", "quit"):
            self.quit()
        elif cmd == "q!":
            self.running = False
        elif cmd in ("wq", "wq!", "x", "x!"):
            err = self.doc.save()
            if err:
                self.set_message(err, "error")
            else:
                self.running = False
        elif cmd in ("help", "h"):
            self.open_help()
        elif not cmd:
            self.set_message("Command cancelled")
        else:
            self.set_message(f"Unknown command ':{cmd}' - try :help", "warn")

    def save(self) -> None:
        if not self.doc.path:
            self.command_kind = "saveas"
            self.command = ""
            self.mode = "COMMAND"
            self.set_message("Type a filename")
            return
        err = self.doc.save()
        self.set_message(err or f"Saved {self.doc.filename}", "error" if err else "info")

    def quit(self, force: bool = False) -> None:
        if self.doc.modified and not force:
            self.confirm = True
            self.set_message("Unsaved changes")
            return
        self.running = False

    def search_next(self, pattern: str | None = None) -> None:
        pattern = pattern if pattern is not None else self.last_search
        if not pattern:
            self.set_message("No search pattern (use /text or Ctrl+F)", "warn")
            return
        self.last_search = pattern
        row, col = self.cursor.row, self.cursor.col
        order = [(row, col + 1)]
        order += [(r, 0) for r in range(row + 1, len(self.doc.lines))]
        order += [(r, 0) for r in range(0, row)]
        order += [(row, 0)]
        needle = pattern.lower()
        for r, start in order:
            line = self.doc.lines[r].lower()
            found = line.find(needle, start)
            if found != -1:
                self.move_to(r, found)
                self.set_message(f"Found '{pattern}' at line {r + 1}")
                return
        self.set_message(f"Pattern not found: '{pattern}'", "warn")

    # --- rendering --------------------------------------------------------- #
    def _help_entries(self) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        if self.confirm:
            return [("y", "Save & quit"), ("n", "Discard & quit"), ("ESC/Ctrl+C", "Cancel")], []
        if self.command_kind == "saveas":
            return [("Enter", "Save file"), ("ESC/Ctrl+C", "Cancel")], []
        if self.command_kind == "open":
            return [("Enter", "Open file"), ("ESC/Ctrl+C", "Cancel")], []
        if self.command_kind == "search":
            return [("Enter", "Find next"), ("ESC/Ctrl+C", "Cancel"), ("n", "Repeat")], []
        if self.command_kind == "command":
            return [(":w", "Save"), (":q", "Quit"), (":wq", "Save+Quit"),
                    (":q!", "Force"), (":help", "Help")], []
        if self.pending:
            key = self.pending
            return [(f"{key}{key}", "Delete line" if key == "d" else "Yank line"),
                    ("Any key", "Cancel")], []
        if self.mode == "INSERT":
            return [
                ("ESC", "Normal"), ("Enter", "New line"), ("Backspace/Del", "Erase"),
                ("Tab", "4 spaces"), ("Arrows", "Move"),
            ], [
                ("Ctrl+S", "Save"), ("Ctrl+Q", "Quit"), ("Ctrl+Z", "Undo"),
                ("Ctrl+V", "Paste"), ("Ctrl+A/E", "Ends"), ("F1", "Help"),
            ]
        return [
            ("i", "Insert"), ("a", "Append"), ("o", "New"), ("Arrows", "Move"),
            ("g/G", "Top/Bot"), ("dd/yy/p", "Lines"), ("?", "Help"),
        ], [
            ("Ctrl+S", "Save"), ("Ctrl+Q", "Quit"), ("Ctrl+Z", "Undo"),
            ("Ctrl+F", "Find"), ("Ctrl+C/X/V", "Clip"),
        ]

    def _render_help_line(self, entries: list[tuple[str, str]], width: int) -> str:
        parts: list[str] = []
        used = 0
        for key, desc in entries:
            piece = f"{Style.KEY}{key}{Style.BAR_DIM} {desc}{Style.RESET}"
            piece_width = text_width(f"{key} {desc}")
            if parts and used + 2 + piece_width > width:
                break
            if not parts and piece_width > width:
                return truncate_text(f"{key} {desc}", width)
            if parts:
                parts.append("  ")
                used += 2
            parts.append(piece)
            used += piece_width
        return "".join(parts) + " " * max(0, width - used)

    def _statusline(self, width: int) -> str:
        badge = {
            "NORMAL": Style.BADGE_NORMAL,
            "INSERT": Style.BADGE_INSERT,
            "COMMAND": Style.BADGE_COMMAND,
        }[self.mode]
        badge_plain = f" {self.mode:<7} "
        cur_x = screen_col(self.doc.lines[self.cursor.row], self.cursor.col) + 1
        row_info = f"{self.cursor.row + 1}/{len(self.doc.lines)}"
        if width >= 46:
            right = f" Ln {row_info}  Col {cur_x} "
        elif width >= 32:
            right = f" Ln {row_info} C{cur_x} "
        elif width >= 24:
            right = f" {row_info} C{cur_x} "
        else:
            right = f" {self.cursor.row + 1}:{cur_x} "
        mod_plain = "[+] " if self.doc.modified else ""
        # Fit filename and message into the remaining space, dropping message first.
        space = width - text_width(badge_plain) - text_width(right) - len(mod_plain)
        name = truncate_text(self.doc.filename, max(0, min(text_width(self.doc.filename), space - 1)))
        msg_plain = truncate_text(self.message, max(0, space - text_width(name) - 4))
        left_parts = (
            f" {badge}{self.mode:<7}{Style.RESET}{Style.BAR_BG} "
            f"{Style.BAR_FG}{name} "
        )
        if self.doc.modified:
            left_parts += f"{Style.WARN}[+]{Style.RESET}{Style.BAR_BG}{Style.BAR_FG} "
        sep = f"{Style.SEP}{glyph('│')} {Style.RESET}{Style.BAR_BG}" if msg_plain else ""
        msg_color = {"info": Style.BAR_DIM, "warn": Style.WARN, "error": Style.ERROR}[self.message_kind]
        left_parts += f"{sep}{msg_color}{msg_plain}{Style.RESET}{Style.BAR_BG}"
        used = (
            text_width(badge_plain) + text_width(name) + 1 + len(mod_plain)
            + (2 if msg_plain else 0) + text_width(msg_plain) + text_width(right)
        )
        return Style.BAR_BG + left_parts + " " * max(0, width - used) + Style.BAR_FG + right + Style.RESET

    def _match_columns(self, line: str) -> set[int]:
        if not self.last_search:
            return set()
        needle = self.last_search.lower()
        hay = line.lower()
        cols: set[int] = set()
        start = 0
        while len(cols) < 80:
            found = hay.find(needle, start)
            if found == -1:
                break
            begin = screen_col(line, found)
            end = begin + max(1, screen_col(line, found + len(needle)) - begin)
            cols.update(range(begin, end))
            start = found + max(1, len(needle))
        return cols

    def _render_line(self, row: int, width: int, num_width: int) -> str:
        active = row == self.cursor.row
        if row >= len(self.doc.lines):
            gutter = f"{Style.GUTTER}{' ' * num_width} {Style.SEP}{glyph('│')}{Style.RESET} {Style.TILDE}~{Style.RESET}"
            return gutter + " " * max(0, width - 1)
        num_color = Style.GUTTER_ACTIVE if active else Style.GUTTER

        line = self.doc.lines[row]
        cells = line_cells(line)
        start, end = self.scroll_x, min(len(cells), self.scroll_x + width)
        if start < len(cells) and cells[start] == "":
            start += 1  # never begin on the second column of a wide character
        if end < len(cells) and cells[end] == "":
            end -= 1  # never cut a wide character in half at the right edge
        chunk = cells[start:end]
        cur_x = screen_col(line, self.cursor.col) - start
        if start > 0 and end < len(cells) and chunk and cur_x != 0 and chunk[0] != "":
            chunk[0] = glyph("‹")
        if end < len(cells) and chunk and cur_x != width - 1 and chunk[-1] != "":
            chunk[-1] = glyph("›")
        chunk.extend([" "] * (width - len(chunk)))

        highlights = self._match_columns(line)
        cursor_style = Style.CURSOR_NORMAL if self.mode != "INSERT" else Style.CURSOR_INSERT
        out: list[str] = []
        i = 0
        while i < width:
            cell = chunk[i]
            abs_x = start + i
            if active and i == cur_x:
                if abs_x + 1 < len(cells) and cells[abs_x + 1] == "" and i + 1 < width:
                    out.append(f"{cursor_style}  {Style.RESET}")
                    i += 2
                else:
                    shown = " " if char_width(cell or " ") > 1 else (cell or " ")
                    out.append(f"{cursor_style}{shown}{Style.RESET}")
                    i += 1
            elif cell == "":
                i += 1  # second column of a wide character; already emitted
            elif char_width(cell) > 1 and i + 1 >= width:
                out.append(f"{Style.TEXT} {Style.RESET}")
                i += 1  # wide char cannot fit in the last column
            elif abs_x in highlights:
                out.append(f"{Style.SEARCH_HL}{cell}{Style.RESET}")
                i += 1
            else:
                out.append(f"{Style.TEXT}{cell}{Style.RESET}")
                i += 1
        num = f"{num_color}{row + 1:>{num_width}} {Style.SEP}{glyph('│')}{Style.RESET}{Style.BAR_DIM} "
        return num + "".join(out) + Style.RESET

    def _render_help_overlay(self, rows: int, width: int) -> list[str]:
        """Draw a compact, scrollable help box inside the editor area."""
        box_w = min(width - 2, 60)
        box_h = min(rows - 2, len(self.HELP_LINES) + 3)
        body_rows = self._help_body_rows()
        if body_rows == 0:
            frame = ["" for _ in range(rows)]
            msg = truncate_text(f"{Style.EDGE}Help needs a larger terminal window{Style.RESET}", width)
            frame[0] = msg + " " * max(0, width - text_width(msg))
            return [row + " " * max(0, width - text_width(row)) for row in frame]
        left = max(0, (width - box_w) // 2)
        top = max(0, (rows - box_h) // 2)
        frame = ["" for _ in range(rows)]
        title = " EasyVim Help "
        frame[top] = (
            " " * left + Style.EDGE + "+" + title
            + "-" * max(0, box_w - 2 - text_width(title)) + "+" + Style.RESET
        )
        for idx in range(body_rows):
            line_idx = self.help_scroll + idx
            text = self.HELP_LINES[line_idx] if line_idx < len(self.HELP_LINES) else ""
            body = truncate_text(text, box_w - 4)
            header = bool(text) and text[0] != " " and text.isupper()
            color = Style.KEY if header else Style.BAR_FG
            frame[top + 1 + idx] = (
                " " * left + Style.EDGE + "|" + Style.RESET + "  "
                + color + body + Style.RESET + " " * (box_w - 4 - text_width(body))
                + Style.EDGE + "|" + Style.RESET
            )
        max_scroll = max(0, len(self.HELP_LINES) - body_rows)
        hint = "Up/Dn scroll  ESC/q close" if max_scroll else "Press ESC or q to close"
        if text_width(hint) + 5 <= box_w - 2:
            inner = "-" + f" {Style.WARN}{hint}{Style.RESET} " + "-" * (box_w - 5 - text_width(hint))
        else:
            inner = "-" * (box_w - 2)
        frame[top + box_h - 1] = " " * left + Style.EDGE + "+" + inner + "+" + Style.RESET
        return [row + " " * max(0, width - text_width(row)) for row in frame]

    def build_frame(self) -> str:
        width, height = self.size
        rows = self.text_rows()
        num_width = max(3, len(str(len(self.doc.lines))))
        text_w = self.text_columns()
        self.ensure_visible()

        frame: list[str] = []
        if self.help_open:
            frame.extend(self._render_help_overlay(rows, width))
        else:
            for r in range(rows):
                frame.append(self._render_line(self.scroll_y + r, text_w, num_width) + Style.RESET)
        frame.append(self._statusline(width))

        help_entries = self._help_entries()
        if self.confirm:
            prompt = f"{Style.WARN}Unsaved changes - Save and quit? (y/n/ESC) "
        elif self.command_kind == "saveas":
            prompt = f"{Style.KEY}Save as: {Style.BAR_FG}{self.command}"
        elif self.command_kind == "open":
            prompt = f"{Style.KEY}Open: {Style.BAR_FG}{self.command}"
        elif self.command_kind:
            prefix = "/" if self.command_kind == "search" else ":"
            prompt = f"{Style.KEY}{prefix}{Style.BAR_FG}{self.command}"
        else:
            prompt = None

        line1, line2 = help_entries
        if prompt is not None:
            frame.append(self._render_help_line(line1, width))
            filled = truncate_text(prompt, width)
            filled += " " * max(0, width - text_width(filled))
            frame.append(Style.BAR_BG + filled + Style.RESET)
        else:
            frame.append(Style.BAR_BG + self._render_help_line(line1, width) + Style.RESET)
            frame.append(Style.BAR_BG + self._render_help_line(line2, width) + Style.RESET)

        return Style.HIDE_CURSOR + Style.HOME + "\r\n".join(frame) + Style.CLEAR_TO_END + Style.RESET

    def render(self) -> None:
        try:
            cols, lines = os.get_terminal_size()
            self.size = (max(20, cols), max(6, lines))
        except (OSError, ValueError):
            pass
        try:
            self.out.write(self.build_frame())
            self.out.flush()
        except (OSError, UnicodeError):
            pass


def has_console_input() -> bool:
    """Check for a real Windows console input handle before entering full-screen mode."""
    if os.name != "nt":
        return True
    try:
        kernel32 = _console_api()
        handle = kernel32.GetStdHandle(0xFFFFFFF6)  # STD_INPUT_HANDLE (-10)
        mode = ctypes.c_uint32()
        return bool(kernel32.GetConsoleMode(handle, ctypes.byref(mode)))
    except Exception:
        return False


def main(argv: list[str]) -> int:
    path = argv[1] if len(argv) > 1 else None
    if len(argv) > 2:
        print("Usage: python easyvim.py [file]")
        return 1
    if not has_console_input():
        print("EasyVim needs an interactive console (PowerShell or Windows Terminal).")
        print("Usage: python easyvim.py [file]")
        return 1
    try:
        EasyVim(path).run()
    except Exception as exc:
        sys.stdout.write(Style.RESET + Style.SHOW_CURSOR)
        print(f"EasyVim could not start: {exc}")
        print("Tip: run in Windows Terminal or PowerShell: python easyvim.py <file>")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
