"""
Watches a long Panelyze job (spec 41) on Windows and adds a row to a CSV file every minute: the app's memory (with the processes it started, e.g. the MangaDex downloader or Chrome for comix.to), its GPU memory and use, the whole computer's CPU use, free memory, free disk space, and the last line of the log. A slow memory leak shows as "private_mb" climbing hour after hour; a slowdown as the log's chapter count moving slower.

Run it in a second terminal while the job runs (Ctrl+C stops it):

    python benchmarks/scripts/durability_monitor.py --csv dragon-ball.csv
    python benchmarks/scripts/durability_monitor.py --match test_long_run --log run.log --csv run.csv

It finds the app by its command line ("gui.py" by default), or takes "--pid". No package to install: it asks PowerShell.
"""

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

POWERSHELL_QUERY = r"""
$processes = Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId, CommandLine, PrivatePageCount, WorkingSetSize, HandleCount
$os = Get-CimInstance Win32_OperatingSystem | Select-Object FreePhysicalMemory
$counters = (Get-Counter -ErrorAction SilentlyContinue -Counter '\GPU Process Memory(*)\Dedicated Usage', '\GPU Engine(*)\Utilization Percentage', '\Processor(_Total)\% Processor Time').CounterSamples | Select-Object Path, CookedValue
@{processes = $processes; os = $os; counters = $counters} | ConvertTo-Json -Depth 3 -Compress
"""

COLUMNS = [
    "time",
    "minutes",
    "processes",
    "private_mb",
    "working_set_mb",
    "handles",
    "gpu_memory_mb",
    "gpu_use_percent",
    "cpu_percent",
    "free_memory_mb",
    "free_disk_gb",
    "log",
]


def ask_powershell():
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", POWERSHELL_QUERY],
        capture_output=True,
        text=True,
        timeout=120,
    )
    return json.loads(result.stdout)


def find_app(processes, pid, match):
    """
    The app's process id: "pid", or the oldest process whose command line has "match" (not this script's own).
    """
    if pid:
        return pid
    candidates = [
        process
        for process in processes
        if match in (process.get("CommandLine") or "")
        and "durability_monitor" not in (process.get("CommandLine") or "")
        and "powershell" not in (process.get("CommandLine") or "").lower()
    ]
    return min(p["ProcessId"] for p in candidates) if candidates else None


def get_family(processes, app_pid):
    """
    The app and every process it started, and those started, and so on.
    """
    family = {app_pid}
    added = True
    while added:
        added = False
        for process in processes:
            if (
                process["ParentProcessId"] in family
                and process["ProcessId"] not in family
            ):
                family.add(process["ProcessId"])
                added = True
    return [p for p in processes if p["ProcessId"] in family]


def read_last_line(path):
    if not path or not os.path.isfile(path):
        return ""
    with open(path, "rb") as file:
        file.seek(0, os.SEEK_END)
        file.seek(max(0, file.tell() - 4000))
        lines = [
            line.strip()
            for line in file.read().decode("utf-8", "replace").splitlines()
            if line.strip()
        ]
    return lines[-1][:200] if lines else ""


def take_sample(args, started_at):
    data = ask_powershell()
    processes = data["processes"]
    app_pid = find_app(processes, args.pid, args.match)
    family = get_family(processes, app_pid) if app_pid else []
    pids = {f"pid_{p['ProcessId']}_" for p in family}
    gpu_memory = gpu_use = cpu = 0.0
    for counter in data.get("counters") or []:
        path = counter["Path"].lower()
        value = counter["CookedValue"] or 0
        if "processor(_total)" in path:
            cpu = value
        elif any(pid in path for pid in pids):
            if "dedicated usage" in path:
                gpu_memory += value
            # The 3D and compute engines are where the AI runs.
            elif "utilization percentage" in path and (
                "engtype_3d" in path or "engtype_compute" in path
            ):
                gpu_use += value
    return {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "minutes": round((time.monotonic() - started_at) / 60, 1),
        "processes": len(family),
        "private_mb": round(sum(p["PrivatePageCount"] or 0 for p in family) / 2**20),
        "working_set_mb": round(sum(p["WorkingSetSize"] or 0 for p in family) / 2**20),
        "handles": sum(p["HandleCount"] or 0 for p in family),
        "gpu_memory_mb": round(gpu_memory / 2**20),
        "gpu_use_percent": round(min(gpu_use, 100)),
        "cpu_percent": round(cpu),
        "free_memory_mb": round(int(data["os"]["FreePhysicalMemory"]) / 1024),
        "free_disk_gb": round(shutil.disk_usage(args.disk).free / 2**30, 1),
        "log": read_last_line(args.log),
    }


def main():
    if sys.platform != "win32":
        sys.exit("This monitor is for Windows (it asks PowerShell).")
    # The log's last line can be in any language (e.g. a Japanese chapter title), which the console's old Windows encoding can't show.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    default_log = os.path.join(
        os.environ.get("LOCALAPPDATA", ""), "Panelyze", "Logs", "panelyze.log"
    )
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--csv", default="durability.csv", help="the file to add to")
    parser.add_argument("--pid", type=int, help="the app's process id")
    parser.add_argument(
        "--match", default="gui.py", help="finds the app by its command line"
    )
    parser.add_argument("--log", default=default_log, help="the log to read")
    parser.add_argument(
        "--disk",
        default=os.path.expanduser("~"),
        help="a folder on the disk the job saves to",
    )
    parser.add_argument("--every", type=float, default=60, help="seconds")
    args = parser.parse_args()

    new_file = not os.path.exists(args.csv)
    started_at = time.monotonic()
    with open(args.csv, "a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        if new_file:
            writer.writeheader()
        while True:
            try:
                row = take_sample(args, started_at)
            except Exception as error:
                print(f"Couldn't take a sample: {error}")
            else:
                writer.writerow(row)
                file.flush()
                print(
                    f"{row['time']}  {row['private_mb']:>6} MB  GPU {row['gpu_memory_mb']:>5} MB {row['gpu_use_percent']:>3}%  CPU {row['cpu_percent']:>3}%  {row['log'][:60]}"
                )
            time.sleep(args.every)


if __name__ == "__main__":
    main()
