import argparse
import os
from pathlib import Path
import signal
import subprocess
import time


WATCH_DIRS = ("src", "fonts")
WATCH_FILES = (".env", "emulator_config.json")
WATCH_SUFFIXES = (".py", ".bdf")
POLL_INTERVAL_SECONDS = 0.5
RESTART_BACKOFF_SECONDS = 2.0


def collect_watch_files(root):
    root = Path(root)
    files = []

    for directory in WATCH_DIRS:
        path = root / directory
        if path.exists():
            files.extend(
                item
                for item in path.rglob("*")
                if item.is_file() and item.suffix in WATCH_SUFFIXES
            )

    for filename in WATCH_FILES:
        path = root / filename
        if path.exists():
            files.append(path)

    return sorted(set(files))


def snapshot(root):
    return {
        path: path.stat().st_mtime_ns
        for path in collect_watch_files(root)
    }


def stop_process(process):
    if process.poll() is not None:
        return

    if hasattr(os, "killpg"):
        os.killpg(process.pid, signal.SIGTERM)
    else:
        process.terminate()

    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if hasattr(os, "killpg"):
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait()


def run_with_reload(command, root):
    root = Path(root)
    previous_snapshot = snapshot(root)
    process = None
    last_start = 0.0
    stopping = False

    def handle_stop(signum, frame):
        nonlocal stopping
        stopping = True
        if process is not None:
            stop_process(process)

    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)

    print("Watching src/, fonts/, .env, and emulator_config.json")
    print("Restarting local display when watched files change")

    while not stopping:
        if process is None or process.poll() is not None:
            if process is not None:
                print(
                    f"Local display exited with code {process.returncode}. "
                    "Restarting shortly..."
                )
                elapsed_since_start = time.monotonic() - last_start
                if elapsed_since_start < RESTART_BACKOFF_SECONDS:
                    time.sleep(RESTART_BACKOFF_SECONDS - elapsed_since_start)

            last_start = time.monotonic()
            process = subprocess.Popen(
                command,
                cwd=root,
                env=os.environ.copy(),
                start_new_session=hasattr(os, "killpg"),
            )

        time.sleep(POLL_INTERVAL_SECONDS)
        current_snapshot = snapshot(root)

        if current_snapshot != previous_snapshot:
            print("Change detected. Restarting local display...")
            stop_process(process)
            process = None
            previous_snapshot = current_snapshot

    if process is not None:
        stop_process(process)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    command = args.command
    if command and command[0] == "--":
        command = command[1:]

    if not command:
        parser.error("command is required after --")

    run_with_reload(command, Path.cwd())


if __name__ == "__main__":
    main()
