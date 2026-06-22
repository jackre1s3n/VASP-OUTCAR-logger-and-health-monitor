"""Terminal and file logging helpers for the OUTCAR health monitor."""

import sys
from datetime import datetime
from pathlib import Path


NOT_FOUND = "<not found yet>"


class HealthLogger:
    """Print status lines and append compact RMS/sigma snapshots."""

    COLORS = {
        "RMS": "\033[1;32m",
        "sigma": "\033[1;36m",
        "warning": "\033[1;33m",
        "error": "\033[1;31m",
        "reset": "\033[0m",
    }

    def __init__(self, log_path=Path("outcar_health.log"), use_color=True):
        self.log_path = Path(log_path)
        self.use_color = use_color

    def print_startup(self, outcar_path, log_path=None, interval=60, tail_bytes=None, once=False):
        log_path = self.log_path if log_path is None else Path(log_path)
        mode = "once" if once else f"every {interval:g} s"
        pieces = [
            f"[{self.timestamp()}] Monitoring OUTCAR: {Path(outcar_path)}",
            f"  log: {log_path}",
            f"  mode: {mode}",
        ]
        if tail_bytes is not None:
            pieces.append(f"  startup tail bytes: {tail_bytes}")
        print("\n".join(pieces), flush=True)

    def print_status(self, rms_line, sigma_line, rms_changed=False, sigma_changed=False):
        print(
            f"RMS: {self._colorize('RMS', self.display_line(rms_line), rms_changed)}",
            flush=True,
        )
        print(
            f"sigma: {self._colorize('sigma', self.display_line(sigma_line), sigma_changed)}",
            flush=True,
        )

    def write_snapshot(
        self,
        event="CHECK",
        rms_line=None,
        sigma_line=None,
        rms_changed=False,
        sigma_changed=False,
    ):
        if self.log_path.parent:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)

        record = (
            f"{self.timestamp()} | {event} | "
            f"RMS={self.display_line(rms_line)} | "
            f"sigma={self.display_line(sigma_line)} | "
            f"changed=RMS:{self.yes_no(rms_changed)},sigma:{self.yes_no(sigma_changed)}\n"
        )
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(record)

    def print_warning(self, message):
        print(f"[{self.timestamp()}] {self._colorize('warning', message, True)}", flush=True)

    def print_error(self, message):
        print(f"[{self.timestamp()}] {self._colorize('error', message, True)}", flush=True)

    def print_info(self, message):
        print(f"[{self.timestamp()}] {message}", flush=True)

    @staticmethod
    def timestamp():
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def display_line(value):
        return value if value is not None else NOT_FOUND

    @staticmethod
    def yes_no(value):
        return "yes" if value else "no"

    def _colorize(self, key, text, changed):
        if not self.use_color or not changed or not sys.stdout.isatty():
            return text
        return f"{self.COLORS[key]}{text}{self.COLORS['reset']}"
