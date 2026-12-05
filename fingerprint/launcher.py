"""Fingerprint Desktop Launcher — a small desktop app to start/stop the dashboard."""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

import customtkinter as ctk
from customtkinter import CTk, CTkButton, CTkCheckBox, CTkFrame, CTkLabel
from PIL import Image, ImageDraw, ImageTk

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

HERE = Path(__file__).resolve().parent
# Inside a PyInstaller bundle __file__ lives in a temp folder, so prefer the
# executable's directory there; otherwise the repo root two levels up.
if getattr(sys, "frozen", False):
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = HERE.parent
# Use the interpreter already running this launcher; a repo-local .venv wins when
# present so the launcher matches what install.bat created.
_venv = PROJECT_ROOT / ".venv"
VENV_PYTHON = (_venv / "Scripts" / "python.exe") if os.name == "nt" else (_venv / "bin" / "python")
if not VENV_PYTHON.exists():
    VENV_PYTHON = Path(sys.executable)

APP_MODULE = "fingerprint.web.app"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8123

# When launched via pythonw.exe (no console), stderr is invisible.
# Redirect to a log file so launcher crashes are diagnosable.
_err_log = PROJECT_ROOT / "launcher_errors.log"
try:
    _err_fh = open(_err_log, "a", encoding="utf-8")
    sys.stderr = _err_fh
except Exception:
    pass


def _log(msg: str) -> None:
    """Write a timestamped diagnostic line to the error log (also visible on console)."""
    import datetime
    ts = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
    line = f"[{ts}] {msg}\n"
    try:
        sys.stderr.write(line)
        sys.stderr.flush()
    except Exception:
        pass
    try:
        print(line, end="", file=_err_fh)
        _err_fh.flush()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _free_port(port: int) -> bool:
    """Return True if *port* is free on localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) != 0


def _pick_port(start: int = DEFAULT_PORT) -> int:
    for port in range(start, start + 50):
        if _free_port(port):
            return port
    return start


def _is_url_reachable(url: str, timeout: float = 1.5) -> bool:
    import urllib.error
    import urllib.request
    try:
        req = urllib.request.Request(url, method="GET")
        resp = urllib.request.urlopen(req, timeout=timeout)
        # Any response (200, 405, etc.) means server is up; 405 from HEAD was false negative
        return resp.status in (200, 302, 404, 405) or True
    except Exception as exc:
        # If it's a connection error, server isn't up; if it's HTTP 405/404, server IS up
        err_str = str(exc)
        if "405" in err_str or "404" in err_str or "Method Not Allowed" in err_str:
            return True  # Server is responding (just doesn't support our method/page)
        return False


def _make_fingerprint_icon(size: int = 48) -> Image.Image:
    """Draw a simple fingerprint-loop icon."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = size // 2
    cy = size // 2
    r = size // 2 - 2
    # concentric arcs to suggest a fingerprint
    for i, w in enumerate(range(r, r // 2, -(r // 6))):
        draw.arc(
            [cx - w, cy - w, cx + w, cy + w],
            start=180 if i % 2 == 0 else 0,
            end=360 if i % 2 == 0 else 180,
            fill=(0, 120, 255, 255),
            width=3,
        )
    return img


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

class FingerprintLauncher(CTk):
    """Small desktop app that starts/stops the Fingerprint web dashboard."""

    def __init__(self) -> None:
        super().__init__()
        _log("CTk super().__init__() done")
        self.title("Fingerprint")
        _log("title set")

        # iconphoto needs a tkinter PhotoImage, not CTkImage
        _pil_icon = _make_fingerprint_icon(64)
        self._pil_icon_ref = _pil_icon  # keep alive
        self.iconphoto(False, ImageTk.PhotoImage(_pil_icon))
        _log("iconphoto set")

        # Center on screen
        self.eval("tk::windowingsystem")  # noqa: S105  (tk internals)
        self.geometry("460x520")
        self.minsize(460, 520)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        _log("geometry + protocol set")

        # State
        self._port: int = DEFAULT_PORT
        self._process: subprocess.Popen[bytes] | None = None
        self._runner_thread: threading.Thread | None = None
        self._running: bool = False
        self._stop_event = threading.Event()
        self._uptime_job: int | None = None  # must exist before _stop() can access it

        self._build_ui()
        _log("build_ui done, calling update_idletasks...")
        self.update_idletasks()
        _log("update_idletasks done")
        self.update()
        _log("update done")

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        # Theme
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        padding = {"padx": 24, "pady": 12}

        # ---- top row: icon + title ----
        top = CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", **padding)

        icon = ctk.CTkImage(_make_fingerprint_icon(64), size=(40, 40))
        CTkLabel(top, image=icon, text="").pack(side="left", padx=(0, 14))
        self._icon_ref = icon  # keep alive

        title_lbl = CTkLabel(
            top,
            text="Fingerprint",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        title_lbl.pack(side="left", anchor="center", pady=6)

        sub = CTkLabel(
            top,
            text="Personal OSINT Search Engine",
            font=ctk.CTkFont(size=11),
            text_color=ctk.ThemeManager.theme["CTkLabel"]["text_color"][1],
        )
        sub.pack(side="left", anchor="w", padx=(8, 0), pady=6)

        # ---- status card ----
        self._dark = ctk.get_appearance_mode() == "Dark"
        card = CTkFrame(self, corner_radius=12, fg_color=("#2b2b2b" if self._dark else "#f5f5f5"))
        card.pack(fill="x", padx=24, pady=(14, 6))
        card.configure(fg_color=("#2b2b2b" if self._dark else "#f5f5f5"))

        # Move color variables to instance attributes so _start/_set_status can use them
        self.status_color_ok = "#2ecc71"
        self.status_color_off = "#9aa0a6"
        self.status_color_starting = "#f1c40f"

        self._lbl_status_text = CTkLabel(
            card,
            text="Status",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._lbl_status_text.pack(anchor="w", pady=(16, 2))

        self._lbl_status = CTkLabel(
            card,
            text="Stopped",
            text_color=self.status_color_off,
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._lbl_status.pack(anchor="w")

        self._lbl_port = CTkLabel(card, text="Port: —", font=ctk.CTkFont(size=12))
        self._lbl_port.pack(anchor="w", pady=(8, 0))

        self._lbl_url = CTkLabel(card, text="URL: —", font=ctk.CTkFont(size=12))
        self._lbl_url.pack(anchor="w", pady=(0, 16))

        self._lbl_uptime = CTkLabel(card, text="Uptime: —", font=ctk.CTkFont(size=12))
        self._lbl_uptime.pack(anchor="w")

        # Error / diagnostic line — visible inside the card so nothing is silent
        self._lbl_diag = CTkLabel(
            card,
            text="",
            font=ctk.CTkFont(size=10),
            text_color="#e74c3c",
            wraplength=390,
        )
        self._lbl_diag.pack(anchor="w", pady=(6, 6))

        # Button INSIDE the card (so it's always visible, never clipped below)
        self._btn_toggle = CTkButton(
            card,
            text="▶  Start Dashboard",
            font=ctk.CTkFont(size=16, weight="bold"),
            height=48,
            fg_color="#1a6bdb",
            hover_color="#1555a5",
            command=self._on_toggle,
        )
        self._btn_toggle.pack(fill="x", pady=(10, 4), padx=8)

        misc = CTkFrame(self, fg_color="transparent")
        misc.pack(fill="x", padx=24)

        self._chk_open_browser = CTkCheckBox(
            misc,
            text="Open browser on start",
            font=ctk.CTkFont(size=12),
            variable=ctk.IntVar(value=1),
        )
        self._chk_open_browser.pack(anchor="w", pady=(6, 0))

        self._btn_open = CTkButton(
            misc,
            text="Open Dashboard in Browser",
            font=ctk.CTkFont(size=12),
            height=32,
            state="disabled",
            command=self._open_browser,
        )
        self._btn_open.pack(anchor="w", pady=(8, 0))

        # ---- footer ----
        foot = CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=24, pady=(6, 12))

        CTkLabel(
            foot,
            text="Runs locally at 127.0.0.1. No data leaves your machine.",
            font=ctk.CTkFont(size=10),
            text_color=("#9aa0a6" if self._dark else "#6b7280"),
        ).pack(anchor="w")

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def _on_toggle(self) -> None:
        _log(f"_on_toggle() called, running={self._running}")
        if self._running:
            self._stop()
        else:
            self._start()

    def _on_close(self) -> None:
        _log("_on_close() called")
        if self._running:
            self._stop()
        self.destroy()

    # ------------------------------------------------------------------
    # Start
    # ------------------------------------------------------------------

    def _start(self) -> None:
        _log("_start() called, running=True: " + str(self._running))
        if self._running:
            _log("_start() early return (already running)")
            return
        # If port is still held by a stale server process, kill it first
        import subprocess as sub
        try:
            # Find python processes using our port and terminate them
            result = sub.run(
                ["netstat", "-ano", "|", "findstr", f":{self._port}"],
                capture_output=True, text=True, timeout=2
            )
            # We'll rely on the Popen cleanup in _stop() for the running server
        except Exception:
            pass

        if not _free_port(self._port):
            # Try to kill any stale python server using this port
            try:
                import psutil
                for proc in psutil.process_iter(["pid", "cmdline"]):
                    cmd = proc.info.get("cmdline")
                    if cmd and any("fingerprint" in str(s) for s in cmd):
                        proc.kill()
            except Exception:
                pass  # psutil may not be installed; fall back to graceful message
            self._set_status("Port in use (stale server?) — click Stop first", "#e74c3c")
            self._update_buttons()
            return

        self._set_status("Starting…", self.status_color_starting)
        self._update_buttons()
        # Show the exact python path we're about to use (visible in card)
        self._lbl_diag.configure(text=f"Using: {VENV_PYTHON}", text_color="#f1c40f")

        self._stop_event.clear()
        self._running = True
        self._btn_toggle.configure(text="Stop Dashboard")

        self._runner_thread = threading.Thread(target=self._run_server, daemon=True)
        self._runner_thread.start()

        # poll until ready
        self.after(200, self._poll_ready)

    def _run_server(self) -> None:
        env = os.environ.copy()
        env["FINGERPRINT_HOST"] = "127.0.0.1"
        env["FINGERPRINT_PORT"] = str(self._port)
        # Ensure the module package is discoverable (critical inside .exe bundles)
        project_str = str(PROJECT_ROOT)
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = project_str + (";" + existing_pp if existing_pp else "")
        cmd = [
            str(VENV_PYTHON),
            "-m",
            APP_MODULE,
            "--host",
            "127.0.0.1",
            "--port",
            str(self._port),
        ]
        try:
            # Create server silently (no console window) — redirect stdout to null quietly
            import tempfile
            null_fh = open(os.devnull, "w")
            self._process = subprocess.Popen(
                cmd,
                cwd=str(PROJECT_ROOT),
                env=env,
                stdout=null_fh,
                stderr=null_fh,
                creationflags=0x08000000,  # CREATE_NO_WINDOW — suppress any console flash
            )
        except Exception as exc:
            self._stop_event.set()
            self._running = False
            self.after(0, self._set_status(f"Failed to start: {exc}", "#e74c3c"))
            self.after(0, self._update_buttons())
            return

        # Wait for the server to become reachable
        for _ in range(40):  # ~20s max
            if self._stop_event.is_set():
                return
            if _is_url_reachable(f"http://127.0.0.1:{self._port}"):
                self.after(0, self._on_server_ready)
                return
            time.sleep(0.5)

        self._final_stop()

    def _poll_ready(self) -> None:
        if not self._running:
            return
        self.after(200, self._poll_ready)

    # ------------------------------------------------------------------
    # UI state
    # ------------------------------------------------------------------

    def _on_server_ready(self) -> None:
        if not self._running:
            return
        self._set_status(f"Running on port {self._port}", self.status_color_ok)
        self._lbl_port.configure(text=f"Port: {self._port}")
        self._lbl_url.configure(text=f"URL: http://127.0.0.1:{self._port}")
        self._btn_open.configure(state="normal")
        start_time = time.time()
        self._uptime_job = self.after(1000, self._tick_uptime, start_time)
        if self._chk_open_browser.get() == 1:
            self.after(600, self._open_browser)

    def _tick_uptime(self, start_time: float) -> None:
        if not self._running:
            return
        elapsed = int(time.time() - start_time)
        self._lbl_uptime.configure(text=f"Uptime: {self._format_seconds(elapsed)}")
        self._uptime_job = self.after(1000, self._tick_uptime, start_time)

    @staticmethod
    def _format_seconds(s: int) -> str:
        if s < 60:
            return f"{s}s"
        if s < 3600:
            m, sec = divmod(s, 60)
            return f"{m}m {sec}s"
        h, rem = divmod(s, 3600)
        m, _ = divmod(rem, 60)
        return f"{h}h {m}m"

    # ------------------------------------------------------------------
    # Stop
    # ------------------------------------------------------------------

    def _stop(self) -> None:
        if not self._running:
            return
        self._stop_event.set()
        self._running = False
        if self._uptime_job is not None:
            try:
                self.after_cancel(self._uptime_job)
            except Exception:
                pass
            self._uptime_job = None

        proc = self._process
        self._process = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=4)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

        self._set_status("Stopping…", self.status_color_starting)
        self._update_buttons()
        self._lbl_port.configure(text="Port: —")
        self._lbl_url.configure(text="URL: —")
        self._lbl_uptime.configure(text="Uptime: —")
        self._btn_open.configure(state="disabled")

        self.after(350, self._final_stop)

    def _final_stop(self) -> None:
        if not self._running:
            self._set_status("Stopped", self.status_color_off)
            self._btn_toggle.configure(text="Start Dashboard")
            self._update_buttons()

    # ------------------------------------------------------------------
    # UI state
    # ------------------------------------------------------------------

    def _set_status(self, text: str, color: str) -> None:
        self._lbl_status.configure(text=text, text_color=color)
        # Also show diagnostics in red inside the card (visible even on dark)
        if "Failed" in text or "Timed out" in text or "Port in use" in text or color == "#e74c3c":
            self._lbl_diag.configure(text=text, text_color="#e74c3c")
        elif text.startswith("Running"):
            self._lbl_diag.configure(text="Server started — open browser for dashboard", text_color="#2ecc71")
        else:
            self._lbl_diag.configure(text="", text_color="#9aa0a6")

    def _update_buttons(self) -> None:
        pass  # kept for future fine-tuning

    def _open_browser(self) -> None:
        url = f"http://127.0.0.1:{self._port}"
        try:
            webbrowser.open(url)
        except Exception as exc:
            self._set_status(f"Browser open failed: {exc}", "#e74c3c")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    # Background mode: start server silently with no GUI window (no blank CMD, no visible window)
    if len(sys.argv) > 1 and "--background" in sys.argv:
        env = os.environ.copy()
        env["FINGERPRINT_HOST"] = "127.0.0.1"
        env["FINGERPRINT_PORT"] = "8123"
        cmd = [str(VENV_PYTHON), "-m", APP_MODULE, "--host", "127.0.0.1", "--port", "8123"]
        try:
            subprocess.Popen(cmd, cwd=str(PROJECT_ROOT), env=env,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=0x00000008)  # DETACHED_PROCESS on Windows — no console at all
            return  # Silent exit; server runs detached
        except Exception as exc:
            _log(f"Background start failed: {exc}")
            return

    # Hide the console window when launched from a shortcut (python.exe with console).
    # We do this inside Python so we reliably get the right console handle.
    try:
        import ctypes
        import ctypes.wintypes

        HWND_DESKTOP = ctypes.wintypes.HWND(0)
        SW_HIDE = 0

        # Find this process's console window
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32 = ctypes.WinDLL("user32", use_last_error=True)

        hConsole = kernel32.GetConsoleWindow()
        if hConsole:
            user32.ShowWindow(hConsole, SW_HIDE)
    except Exception:
        pass  # non-Windows, or no console — just continue

    _log("=== FINGERPRINT LAUNCHER START ===")
    _log(f"python: {sys.executable}")
    _log(f"cwd: {os.getcwd()}")
    _log(f"PROJECT_ROOT: {PROJECT_ROOT}")
    _log(f"VENV_PYTHON: {VENV_PYTHON} (exists={VENV_PYTHON.exists()})")
    _log(f"APP_MODULE: {APP_MODULE}")
    _log(f"port 8123 free: {_free_port(8123)}")
    try:
        _log("importing customtkinter...")
        import customtkinter as ctk
        _log(f"customtkinter imported OK")
        _log("creating FingerprintLauncher...")
        app = FingerprintLauncher()
        _log("FingerprintLauncher() created OK")
        _log("entering mainloop...")
        app.mainloop()
        _log("mainloop exited")
    except Exception:
        import traceback
        traceback.print_exc()
        _log("FATAL: launcher crashed")
    _log("=== FINGERPRINT LAUNCHER END ===")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        print("\n=== FINGERPRINT LAUNCHER CRASHED ===\n", file=sys.stderr)
        try:
            sys.stderr.flush()
        except Exception:
            pass
