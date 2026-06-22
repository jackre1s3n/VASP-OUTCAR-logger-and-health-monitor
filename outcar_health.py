#!/usr/bin/env python3
"""Lightweight OUTCAR monitor for the latest RMS and sigma lines.

The script reads a limited tail of OUTCAR at startup, then follows only newly
appended bytes. It never writes to OUTCAR.
"""

import argparse
import sys
import time
from os import SEEK_END
from pathlib import Path

from logger import HealthLogger


DEFAULT_TAIL_BYTES = 5_000_000
PROTECTED_VASP_NAMES = {
    "CONTCAR",
    "INCAR",
    "KPOINTS",
    "OSZICAR",
    "OUTCAR",
    "POSCAR",
    "POTCAR",
    "vasprun.xml",
}
PROTECTED_VASP_NAMES_CASEFOLD = {name.casefold() for name in PROTECTED_VASP_NAMES}


class OutcarHealthMonitor:
    """Read a limited OUTCAR tail first, then follow appended bytes."""

    def __init__(self, outcar_path, tail_bytes):
        self.outcar_path = Path(outcar_path)
        self.tail_bytes = tail_bytes
        self.handle = None
        self.position = 0
        self.pending = ""
        self.latest = {"RMS": None, "sigma": None}

    def close(self):
        if self.handle is not None:
            self.handle.close()
            self.handle = None

    def _reset_seen_lines(self):
        self.pending = ""
        self.latest = {"RMS": None, "sigma": None}

    def initialize_from_tail(self):
        """Open OUTCAR read-only and scan only the last tail_bytes bytes."""
        self.close()
        self._reset_seen_lines()

        self.handle = self.outcar_path.open("rb")
        self.handle.seek(0, SEEK_END)
        size = self.handle.tell()
        start = max(0, size - self.tail_bytes)

        self.handle.seek(start)
        data = self.handle.read()
        self.position = self.handle.tell()

        # A tail read may begin in the middle of a line. Drop that first
        # fragment, but keep any unfinished final line in self.pending.
        if start > 0:
            first_newline = data.find(b"\n")
            data = data[first_newline + 1 :] if first_newline >= 0 else b""

        self._process_lines(self._complete_lines(data))
        return "opened"

    def poll(self):
        """Read only new bytes since the last saved file offset."""
        try:
            size = self.outcar_path.stat().st_size
        except FileNotFoundError:
            self.close()
            self.position = 0
            self._reset_seen_lines()
            return "missing"
        except OSError:
            self.close()
            return "error"

        if self.handle is None:
            try:
                return self.initialize_from_tail()
            except OSError:
                self.close()
                return "error"

        if size < self.position:
            try:
                self.initialize_from_tail()
                return "restarted"
            except OSError:
                self.close()
                return "error"

        self.handle.seek(self.position)
        data = self.handle.read()
        self.position = self.handle.tell()
        self._process_lines(self._complete_lines(data))
        return "ok"

    def _complete_lines(self, data):
        text = data.decode("utf-8", errors="ignore")
        combined = self.pending + text
        pieces = combined.split("\n")

        if combined.endswith("\n"):
            self.pending = ""
            lines = pieces[:-1]
        else:
            self.pending = pieces[-1]
            lines = pieces[:-1]

        return [line.rstrip("\r") for line in lines]

    def _process_lines(self, lines):
        for line in lines:
            if "RMS" in line:
                self.latest["RMS"] = line
            if "sigma" in line:
                self.latest["sigma"] = line


def validate_log_path(outcar_path, log_path, parser):
    log_path = Path(log_path)
    if log_path.name.casefold() in PROTECTED_VASP_NAMES_CASEFOLD:
        parser.error("--log must not point to a protected VASP file name")
    if Path(outcar_path).resolve() == log_path.resolve():
        parser.error("--log must be separate from --outcar")


def changed_flags(latest, previous, have_previous):
    return {
        "RMS": have_previous and latest["RMS"] != previous["RMS"],
        "sigma": have_previous and latest["sigma"] != previous["sigma"],
    }


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return number


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Follow OUTCAR and report only the latest RMS and sigma lines."
    )
    parser.add_argument("--outcar", default="OUTCAR", help="Path to OUTCAR")
    parser.add_argument(
        "--log",
        default="outcar_health.log",
        help="Separate log file for compact timestamped records",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=60.0,
        help="Seconds between polls",
    )
    parser.add_argument(
        "--tail-bytes",
        type=positive_int,
        default=DEFAULT_TAIL_BYTES,
        help="Bytes to read from the end of OUTCAR at startup",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run one check and exit",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable color highlighting for changed lines",
    )
    args = parser.parse_args(argv)

    if args.interval < 0:
        parser.error("--interval must be zero or a positive number")
    if args.interval == 0:
        args.once = True

    validate_log_path(args.outcar, args.log, parser)
    return args


def print_file_status(logger, status, outcar_path):
    if status == "missing":
        logger.print_warning(f"Waiting for OUTCAR: {outcar_path}")
    elif status == "error":
        logger.print_error(f"Could not read OUTCAR: {outcar_path}")
    elif status == "restarted":
        logger.print_error("OUTCAR size decreased; file may have restarted.")
    else:
        logger.print_info(f"OUTCAR status: {status}")


def main(argv=None):
    args = parse_args(argv)
    monitor = OutcarHealthMonitor(args.outcar, args.tail_bytes)
    logger = HealthLogger(log_path=Path(args.log), use_color=not args.no_color)
    previous = {"RMS": None, "sigma": None}
    have_previous = False
    last_status = None

    try:
        logger.print_startup(
            outcar_path=monitor.outcar_path,
            log_path=Path(args.log),
            interval=args.interval,
            tail_bytes=args.tail_bytes,
            once=args.once,
        )

        while True:
            status = monitor.poll()

            if status != last_status and status != "ok":
                print_file_status(logger, status, monitor.outcar_path)

            flags = changed_flags(monitor.latest, previous, have_previous)
            if status not in {"missing", "error"}:
                logger.print_status(
                    rms_line=monitor.latest["RMS"],
                    sigma_line=monitor.latest["sigma"],
                    rms_changed=flags["RMS"],
                    sigma_changed=flags["sigma"],
                )
                previous = monitor.latest.copy()
                have_previous = True

            logger.write_snapshot(
                event=status.upper(),
                rms_line=monitor.latest["RMS"],
                sigma_line=monitor.latest["sigma"],
                rms_changed=flags["RMS"],
                sigma_changed=flags["sigma"],
            )
            last_status = status

            if args.once:
                return 1 if status in {"missing", "error"} else 0

            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nStopped by Ctrl+C.", flush=True)
        logger.write_snapshot(
            event="STOPPED",
            rms_line=monitor.latest["RMS"],
            sigma_line=monitor.latest["sigma"],
        )
        return 0
    finally:
        monitor.close()


if __name__ == "__main__":
    sys.exit(main())
