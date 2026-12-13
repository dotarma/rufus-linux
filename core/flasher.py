"""QThread orchestrator for flashing, formatting, saving images, and checksums."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import QThread, Signal

from .iso_inspector import compute_checksums

WORKER_SCRIPT = Path(__file__).resolve().parent / "flasher_worker.py"


class ChecksumWorker(QThread):
    progress = Signal(float)
    finished_hashes = Signal(dict)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, image_path: str) -> None:
        super().__init__()
        self.image_path = image_path
        self._cancel = False

    def request_cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            res = compute_checksums(
                self.image_path,
                progress_cb=lambda p: self.progress.emit(p),
                cancel_check=lambda: self._cancel,
            )
            if res is None:
                self.cancelled.emit()
            else:
                self.finished_hashes.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc))


class FlashWorker(QThread):
    log_line = Signal(str)
    progress = Signal(float, str)
    succeeded = Signal(str)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, job: Dict[str, object], dry_run: bool = False) -> None:
        super().__init__()
        self.job = dict(job)
        self.dry_run = dry_run
        self._cancel = False
        self._proc: Optional[subprocess.Popen] = None

    def request_cancel(self) -> None:
        self._cancel = True
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def _run_dry_run(self) -> None:
        mode = self.job.get("mode", "iso_mode")
        target_part = self.job.get("target_partition") or ""
        dev = target_part or self.job.get("device", "/dev/sdX")
        fs = self.job.get("file_system", "FAT32")
        scheme = self.job.get("partition_scheme", "GPT")
        free_mb = int(self.job.get("leave_free_space_mb") or 0)
        extra = ""
        if target_part:
            extra += " [PARTITION-ONLY]"
        if free_mb > 0:
            extra += f" [LEAVE {free_mb} MiB FREE]"
        self.log_line.emit(f"[DRY-RUN] Simulating {mode} on {dev} ({scheme}/{fs}){extra} — NO DATA WRITTEN")
        steps = [
            (8.0, "Closing existing volume..."),
            (18.0, "Clearing MBR/PBR/GPT structures..."),
            (28.0, f"Partitioning ({scheme})..."),
            (42.0, f"Formatting ({fs})..."),
            (65.0, "Copying ISO files: 50%" if mode == "iso_mode" else "Writing image: 50%"),
            (88.0, "Copying ISO files: 95%" if mode == "iso_mode" else "Writing image: 95%"),
            (96.0, "Finalizing, please wait..."),
            (100.0, "READY"),
        ]
        for pct, msg in steps:
            if self._cancel:
                self.cancelled.emit()
                return
            self.progress.emit(pct, msg)
            self.log_line.emit(f"[DRY-RUN] {pct:5.1f}% - {msg}")
            time.sleep(0.35)
        self.succeeded.emit("Dry-run simulation completed (no disk was modified).")

    def run(self) -> None:
        if self.dry_run:
            self._run_dry_run()
            return

        job_file = None
        try:
            self.job["owner_uid"] = os.getuid()
            self.job["owner_gid"] = os.getgid()
            fd, job_file = tempfile.mkstemp(prefix="rufus_job_", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.job, f, indent=2)

            if os.geteuid() == 0:
                cmd = [sys.executable, str(WORKER_SCRIPT), "--job", job_file]
            else:
                cmd = ["pkexec", sys.executable, str(WORKER_SCRIPT), "--job", job_file]

            self.log_line.emit(f"Launching privileged worker: {' '.join(cmd)}")
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )

            done_msg = None
            err_msg = None
            assert self._proc.stdout is not None
            for raw in self._proc.stdout:
                if self._cancel:
                    break
                line = raw.rstrip("\r\n")
                if line.startswith("LOG|"):
                    self.log_line.emit(line[4:])
                elif line.startswith("PROGRESS|"):
                    parts = line.split("|", 2)
                    if len(parts) == 3:
                        try:
                            pct = float(parts[1])
                        except ValueError:
                            pct = 0.0
                        self.progress.emit(pct, parts[2])
                elif line.startswith("ERROR|"):
                    err_msg = line[6:]
                    self.log_line.emit(f"ERROR: {err_msg}")
                elif line.startswith("DONE|"):
                    done_msg = line[5:]
                    self.log_line.emit(done_msg)
                elif line:
                    self.log_line.emit(line)

            stderr_out = ""
            if self._proc.stderr:
                stderr_out = self._proc.stderr.read().strip()
            rc = self._proc.wait()

            if self._cancel:
                self.cancelled.emit()
            elif rc == 0:
                self.succeeded.emit(done_msg or "Success.")
            else:
                if rc in {126, 127} and not err_msg:
                    err_msg = "Authentication dismissed or pkexec unavailable."
                self.failed.emit(err_msg or stderr_out or f"Worker exited with code {rc}")
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            if job_file and os.path.exists(job_file):
                try:
                    os.unlink(job_file)
                except Exception:
                    pass
