#!/usr/bin/env python3
"""Interactive Linux shutdown evidence. Scene and core checks require the owner."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[3]
SCENES = ["title"] * 7 + ["paused"] * 7 + ["driving"] * 6 + ["loading", "mission transition"]
MARKERS = ("window_close renderer_begin renderer_end workers_joined runtime_returned "
           "controllers_closed audio_closed window_destroyed sdl_quit host_cleanup_complete").split()


def capture(command, env, path, timeout):
    markers = []
    closed = None

    def read_events(stream, log):
        nonlocal closed
        for line in stream:
            if line.startswith(b"BTGA_SHUTDOWN "):
                marker = line.decode(errors="replace").strip().split(" ", 1)[1]
                if marker == "window_close":
                    closed = time.monotonic()
                markers.append(marker)
            log.write(line)

    with path.open("xb") as log, subprocess.Popen(
            command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        reader = threading.Thread(target=read_events, args=(child.stdout, log))
        reader.start()
        try:
            # A blocking wait avoids the polling delay of wait(timeout).
            guard = threading.Timer(timeout, child.kill)
            guard.start()
            child.wait()
            end = time.monotonic()
        finally:
            guard.cancel()
            if child.poll() is None:
                child.kill()
                child.wait()
            reader.join()
    elapsed = round((end - closed) * 1000, 2) if closed is not None else None
    return {"exit": child.returncode, "markers": markers, "close_to_exit_ms": elapsed,
            "clean": child.returncode == 0 and markers == MARKERS and elapsed is not None and elapsed >= 0}


def main():
    binary = ROOT / "build-pc-rt64/BattleTanxGA"
    rom = Path(os.environ["BTGA_ROM"]).resolve()
    if not binary.is_file() or not rom.is_file():
        raise SystemExit("Check the Release executable and BTGA_ROM")
    os.umask(0o077)
    directory = Path(tempfile.mkdtemp(prefix="bt018-soak.", dir=Path.home()))
    (directory / "start").write_text(datetime.now().astimezone().isoformat(timespec="seconds") + "\n")
    print(f"Private evidence {directory}", flush=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("BTGA_")}
    env.update(BTGA_DATA_DIR=str(directory / "profile"), BTGA_SHUTDOWN_TRACE="1",
               BTGA_TEXTURE_PACK_ONLY="1", BTGA_PRESENTATION_PRESET="vertical-slice")
    for index, scene in enumerate(SCENES, 1):
        print(f"{index}/{len(SCENES)} • Close the window during {scene}", flush=True)
        result = capture([binary, "--play", rom], env, directory / f"{index}.log", 900)
        print(result, flush=True)
        confirmed = result["clean"] and input(f"Closed during {scene}? Type yes to confirm > ").strip() == "yes"
        with (directory / "results.jsonl").open("a") as output:
            print(json.dumps(dict(result, scene=scene, confirmed=confirmed)), file=output)
        if not confirmed:
            raise SystemExit("Stopped. Keep the local log and check host cores.")
    print("22 closes confirmed. Check host coredumpctl before accepting.")


if __name__ == "__main__":
    main()
