"""Generate Windows shortcuts for the Fingerprint launcher using a custom icon."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import winshell
from PIL import Image

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent
DESKTOP = Path(os.environ["USERPROFILE"]) / "Desktop"

DEFAULT_ICON = PROJECT_ROOT / "App Icon.png"


def ensure_png(path: Path) -> Path:
    """Ensure *path* is a PNG (convert if needed) and return the PNG path."""
    if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".ico"):
        if path.suffix.lower() in (".jpg", ".jpeg", ".bmp", ".gif"):
            png_path = path.with_suffix(".png")
            Image.open(path).convert("RGBA").save(png_path)
            return png_path
        return path
    raise ValueError(f"Unsupported icon format: {path}")


def create_shortcut(
    target_exe: Path,
    script_path: Path,
    workdir: str,
    icon_path: Path,
    dest: Path,
    description: str,
) -> Path:
    with winshell.shortcut(str(dest)) as link:
        link.path = str(target_exe)
        link.arguments = f'"{script_path}"'
        link.workingDirectory = workdir
        link.description = description
        link.showCmd = 1  # SW_SHOWNORMAL
        link.iconLocation = f"{icon_path},0"
    return dest


def create_shortcuts(icon_path: Path) -> tuple[Path, Path]:
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable).with_name("python.exe")
        print(f"note: pythonw.exe not found, using {pythonw.name} instead")

    exe = pythonw if pythonw.exists() else Path(sys.executable)
    script = HERE / "launcher.py"

    desktop_lnk = DESKTOP / "Fingerprint.lnk"
    project_lnk = PROJECT_ROOT / "Fingerprint Launcher.lnk"

    create_shortcut(
        exe, script, str(PROJECT_ROOT), icon_path, desktop_lnk,
        "Fingerprint — Personal OSINT Search Engine (local dashboard)",
    )
    print(f"desktop shortcut: {desktop_lnk}")

    create_shortcut(
        exe, script, str(PROJECT_ROOT), icon_path, project_lnk,
        "Fingerprint Launcher",
    )
    print(f"project shortcut: {project_lnk}")

    return desktop_lnk, project_lnk


def main() -> None:
    icon_src = sys.argv[1] if len(sys.argv) > 1 else str(DEFAULT_ICON)
    icon_path = Path(icon_src).expanduser().resolve()
    if not icon_path.exists():
        print(f"icon not found: {icon_path}", file=sys.stderr)
        sys.exit(1)

    png_icon = ensure_png(icon_path)
    print(f"using icon: {png_icon}")

    print("\nCreating shortcuts...")
    desktop_lnk, project_lnk = create_shortcuts(png_icon)

    print("\nDone.")
    print(f"  Desktop shortcut : {desktop_lnk}")
    print(f"  Project shortcut : {project_lnk}")
    print(f"  Icon             : {png_icon}")
    print("\nDouble-click either shortcut to launch the Fingerprint dashboard.")


if __name__ == "__main__":
    main()
