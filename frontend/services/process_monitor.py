"""Real-time host OS, Python runtime, and SQLite process telemetry (no simulated data)."""

from __future__ import annotations

import csv
import ctypes
from datetime import datetime, timezone
import io
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "database" / "sentinel.db"


def _windows_memory_stats() -> dict[str, Any]:
    """Read real physical memory stats on Windows via GlobalMemoryStatusEx."""
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
    total_gb = round(stat.ullTotalPhys / (1024**3), 2)
    avail_gb = round(stat.ullAvailPhys / (1024**3), 2)
    used_gb = round(max(0.0, total_gb - avail_gb), 2)
    return {
        "memory_total_gb": total_gb,
        "memory_used_gb": used_gb,
        "memory_pct": float(stat.dwMemoryLoad),
    }


def _linux_memory_stats() -> dict[str, Any]:
    """Read real physical memory stats from /proc/meminfo on Linux."""
    info: dict[str, int] = {}
    with open("/proc/meminfo", "r", encoding="utf-8") as fh:
        for line in fh:
            parts = line.split(":")
            if len(parts) == 2:
                num = parts[1].strip().split()[0]
                if num.isdigit():
                    info[parts[0]] = int(num)
    total_kb = info.get("MemTotal", 0)
    avail_kb = info.get("MemAvailable", info.get("MemFree", 0))
    if total_kb <= 0:
        return {"memory_total_gb": 0.0, "memory_used_gb": 0.0, "memory_pct": 0.0}
    used_kb = max(0, total_kb - avail_kb)
    return {
        "memory_total_gb": round(total_kb / (1024**2), 2),
        "memory_used_gb": round(used_kb / (1024**2), 2),
        "memory_pct": round((used_kb / total_kb) * 100.0, 1),
    }


def get_host_telemetry() -> dict[str, Any]:
    """Collect real OS, disk, memory, and Python process telemetry."""
    disk = shutil.disk_usage(PROJECT_ROOT)
    disk_total_gb = round(disk.total / (1024**3), 2)
    disk_used_gb = round(disk.used / (1024**3), 2)
    disk_pct = round((disk.used / disk.total) * 100.0, 1) if disk.total else 0.0

    mem = {"memory_total_gb": 0.0, "memory_used_gb": 0.0, "memory_pct": 0.0}
    try:
        if sys.platform.startswith("win"):
            mem = _windows_memory_stats()
        elif Path("/proc/meminfo").exists():
            mem = _linux_memory_stats()
    except Exception:
        pass

    return {
        "captured_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "hostname": platform.node() or "localhost",
        "os": f"{platform.system()} {platform.release()}",
        "python_version": platform.python_version(),
        "current_pid": os.getpid(),
        "cpu_cores": os.cpu_count() or 1,
        "disk_total_gb": disk_total_gb,
        "disk_used_gb": disk_used_gb,
        "disk_pct": disk_pct,
        **mem,
    }


def get_running_processes(limit: int = 15) -> list[dict[str, Any]]:
    """Return real running OS processes on Windows or Linux."""
    current_pid = os.getpid()
    processes: list[dict[str, Any]] = []
    try:
        if sys.platform.startswith("win"):
            proc = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            reader = csv.reader(io.StringIO(proc.stdout))
            for row in reader:
                if len(row) < 5:
                    continue
                name = row[0].strip()
                pid_str = row[1].strip()
                mem_raw = row[4].replace(",", "").replace(" K", "").replace(" KB", "").strip()
                if not pid_str.isdigit():
                    continue
                pid = int(pid_str)
                mem_mb = round(int(mem_raw) / 1024.0, 1) if mem_raw.isdigit() else 0.0
                processes.append(
                    {
                        "PID": pid,
                        "Process": name,
                        "Memory (MB)": mem_mb,
                        "Role": "SENTINEL UI (Current)" if pid == current_pid else (
                            "Python Runtime" if "python" in name.lower() else "OS Process"
                        ),
                    }
                )
            processes.sort(
                key=lambda item: (item["PID"] != current_pid, -float(item["Memory (MB)"])),
            )
        else:
            proc = subprocess.run(
                ["ps", "-eo", "pid,comm,rss,%cpu", "--sort=-rss"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            for line in proc.stdout.splitlines()[1:]:
                parts = line.split()
                if len(parts) < 4 or not parts[0].isdigit():
                    continue
                pid = int(parts[0])
                name = parts[1]
                mem_mb = round(int(parts[2]) / 1024.0, 1) if parts[2].isdigit() else 0.0
                processes.append(
                    {
                        "PID": pid,
                        "Process": name,
                        "Memory (MB)": mem_mb,
                        "Role": "SENTINEL UI (Current)" if pid == current_pid else (
                            "Python Runtime" if "python" in name.lower() else "OS Process"
                        ),
                    }
                )
    except Exception:
        return [
            {
                "PID": current_pid,
                "Process": Path(sys.executable).name,
                "Memory (MB)": 0.0,
                "Role": "SENTINEL UI (Current)",
            }
        ]

    return processes[:limit]


def get_sqlite_process_stats(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Inspect real SQLite database file and row counts."""
    if not db_path.exists():
        return {
            "exists": False,
            "path": str(db_path),
            "size_kb": 0.0,
            "tables": {},
        }
    tables: dict[str, int] = {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=1.0)
        try:
            for tbl in ("tickets", "execution_logs", "approvals", "audit_logs"):
                try:
                    cur = conn.execute(f"SELECT COUNT(*) FROM {tbl}")
                    tables[tbl] = int(cur.fetchone()[0])
                except sqlite3.Error:
                    tables[tbl] = 0
        finally:
            conn.close()
    except sqlite3.Error:
        pass
    return {
        "exists": True,
        "path": str(db_path),
        "size_kb": round(db_path.stat().st_size / 1024.0, 1),
        "tables": tables,
    }
