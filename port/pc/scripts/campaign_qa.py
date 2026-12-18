#!/usr/bin/env python3
"""Bounded Linux campaign feasibility probe. Fixtures stay outside Git."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time
from itertools import zip_longest

FIELDS = ("tick", "combined", "tasks", "objects", "player", "seed", "clock", "campaign",
          "headers", "team", "seed_calls")
MUTATION = range(30, 38)
ACTIVE_TICKS = 90
LIMIT = 2 << 20


def digest(path):
    with path.open("rb") as stream:
        value = hashlib.sha256()
        for block in iter(lambda: stream.read(1 << 20), b""):
            value.update(block)
        return value.hexdigest()


def read_small(path):
    if path.stat().st_size > LIMIT:
        raise ValueError("fixture limit")
    return path.read_text("ascii")


def checkpoints(text):
    result = []
    for line in text.splitlines():
        row = tuple(map(int, line.split()))
        if len(row) != len(FIELDS) or min(row) < 0 or (result and row[0] <= result[-1][0]):
            raise ValueError("invalid checkpoint")
        result.append(row)
    return result


def divergence(expected, actual):
    for a, b in zip_longest(expected, actual):
        if a != b:
            return {"tick": min(r[0] for r in (a, b) if r),
                    "expected": dict(zip(FIELDS, a)) if a else None,
                    "actual": dict(zip(FIELDS, b)) if b else None}
    return None


def complete(rows):
    return (len(rows) == ACTIVE_TICKS and
            all(row[0] == tick and row[-1] > 0 for tick, row in enumerate(rows, 1)))


def altered_inputs(text):
    # Apply an opposing full steering input for eight active ticks. Leave
    # setup, buttons, expected states and the on-disk fixture untouched.
    changed = []
    ticks = []
    for line in text.splitlines():
        phase, tick, buttons, xb, yb = map(int, line.split())
        if phase == 1 and tick in MUTATION:
            ticks.append(tick)
            x = struct.unpack("<f", struct.pack("<I", xb))[0]
            xb = 0xBF800000 if x >= 0 else 0x3F800000
        changed.append(f"{phase} {tick} {buttons} {xb} {yb}")
    if ticks != list(MUTATION):
        raise ValueError("missing mutation interval")
    return "\n".join(changed) + "\n"


def timing(trace):
    # Rows are at the start of each update. Reads between successive rows
    # identify actual consumption, independently of host poll frequency.
    reads = {}
    polls = 0
    for line in trace.splitlines():
        game, setup, tick, polls, count = map(int, line.split())
        if tick:
            reads[tick] = count
    consumed = next((t for t in MUTATION if t in reads and t + 1 in reads
                     and reads[t + 1] > reads[t]), None)
    return polls, consumed


def mutation_result(expected, actual, consumed):
    if not complete(actual) or consumed is None:
        return "inconclusive", "missing mutation evidence"
    first = divergence(expected, actual)
    if first and first["tick"] < consumed:
        return "fail", "divergence before mutation reached controller"
    # A changed clock or RNG alone cannot prove the steering affected play.
    if any(a[-1] != b[-1] for a, b in zip(expected, actual)):
        return "fail", "seed hook count changed"
    for a, b in zip(expected, actual):
        if a[0] >= consumed and any(a[FIELDS.index(k)] != b[FIELDS.index(k)]
                                    for k in ("objects", "player", "campaign", "headers", "team")):
            return "pass", a[0]
    return "fail", "no gameplay divergence"


def launch(command, directory, mode, synthetic, timeout):
    (directory / "qa.isolated").touch()
    env = {k: v for k, v in os.environ.items() if not k.startswith("BTGA_")}
    env.update(BTGA_DATA_DIR=str(directory), BTGA_CAMPAIGN_QA=mode, BTGA_SHUTDOWN_TRACE="1",
               BTGA_TEXTURE_PACK_ONLY="1", BTGA_PRESENTATION_PRESET="vertical-slice")
    start = last = time.monotonic()
    progress = None
    log = directory / "host.log"
    with log.open("wb") as output, subprocess.Popen(
            command, env=env, stdout=output, stderr=subprocess.STDOUT) as child:
        while child.poll() is None:
            states = directory / "qa.states"
            # Poll heartbeat covers menus. Require advancing checkpoints in gameplay.
            size = states.stat().st_size if states.exists() else 0
            if not size:
                with log.open("rb") as stream:
                    stream.seek(max(0, log.stat().st_size - 4096))
                    polls = re.findall(rb"BTGA_QA poll=(\d+)", stream.read())
                current = ("poll", polls[-1] if polls else None)
            else:
                current = ("state", size)
            now = time.monotonic()
            if current != progress:
                progress, last = current, now
            if now - start > timeout or now - last > 30:
                child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                return {"outcome": "inconclusive", "reason": "watchdog", "exit": child.returncode}
            time.sleep(.05)
    with log.open("rb") as stream:
        stream.seek(max(0, log.stat().st_size - 16384))
        tail = stream.read().decode(errors="replace")
    markers = (["SYNTHETIC_SHUTDOWN pak_reloaded host_cleanup_complete"] if synthetic else
               ["BTGA_SHUTDOWN workers_joined", "BTGA_SHUTDOWN host_cleanup_complete"])
    report = {"exit": child.returncode, "cleanup": all(m in tail for m in markers)}
    stop = re.search(r"BTGA_QA stopped tick=(\d+) poll=(\d+) reason=([a-z_]+)", tail)
    if stop:
        report.update(tick=int(stop[1]), poll=int(stop[2]), reason=stop[3])
    if child.returncode == 3 and report["cleanup"]:
        report["outcome"] = "inconclusive"
    elif child.returncode or not report["cleanup"]:
        report["outcome"] = "fail"
    else:
        report["outcome"] = "pass"
    trace = directory / "qa.trace"
    if trace.exists():
        report["polls"], report["mutation_window_read"] = timing(read_small(trace))
    return report


def run(args, fixture):
    synthetic = args.action == "synthetic"
    if synthetic and args.binary.name != "btga_campaign_smoke":
        return {"outcome": "blocked", "reason": "expected the synthetic test executable"}
    if not args.binary.is_file() or not os.access(args.binary, os.X_OK):
        return {"outcome": "blocked", "reason": "missing executable"}
    command = [args.binary.resolve()]
    if not synthetic:
        if not args.rom or not args.rom.is_file():
            return {"outcome": "blocked", "reason": "missing authorized local ROM"}
        command += ["--play", args.rom.resolve()]
    meta = {"version": 2, "scope": "synthetic" if synthetic else "campaign-usa-rev0",
            "seed": 18001, "hz": 30, "active_updates": ACTIVE_TICKS, "preset": "vertical-slice",
            "binary_sha256": digest(args.binary), "save": "fresh", "controller": 0}
    records = []
    result = {"scope": meta["scope"], "runs": records, "equivalent": 0}
    if args.action != "verify":
        fixture.mkdir(mode=0o700, parents=True, exist_ok=False)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            recorded = launch(command, work, "record", synthetic, args.timeout)
            records.append(recorded)
            if recorded["outcome"] != "pass":
                return dict(result, outcome=recorded["outcome"])
            inputs = read_small(work / "qa.inputs")
            states = read_small(work / "qa.states")
            if not inputs or not complete(checkpoints(states)):
                return dict(result, outcome="inconclusive", reason="missing campaign evidence")
            (fixture / "qa.trace").write_text(read_small(work / "qa.trace"))
            (fixture / "qa.inputs").write_text(inputs)
            (fixture / "qa.states").write_text(states)
            for name in ("qa.inputs", "qa.states"):
                meta[name] = digest(fixture / name)
            (fixture / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
        if not synthetic:
            return dict(result, outcome="pass", assertion="recording only")
    else:
        stored = json.loads(read_small(fixture / "manifest.json"))
        for name in ("qa.inputs", "qa.states"):
            read_small(fixture / name)
            meta[name] = digest(fixture / name)
        if meta != stored:
            return dict(result, outcome="blocked", reason="incompatible build or fixture")
    inputs = read_small(fixture / "qa.inputs")
    expected = checkpoints(read_small(fixture / "qa.states"))
    if not complete(expected):
        return dict(result, outcome="blocked", reason="incomplete fixture")
    for attempt in range(4):
        altered = attempt == 3
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "qa.inputs").write_text(altered_inputs(inputs) if altered else inputs)
            run_info = launch(command, work, "verify", synthetic, args.timeout)
            records.append(run_info)
            path = work / "qa.states"
            actual = checkpoints(read_small(path)) if path.exists() else []
            if altered:
                run_info["altered_ticks"] = [MUTATION.start, MUTATION.stop - 1]
            difference = divergence(expected, actual)
            if difference:
                run_info["first_divergence"] = difference
            if run_info["outcome"] != "pass":
                return dict(result, outcome=run_info["outcome"])
            if altered:
                outcome, evidence = mutation_result(expected, actual, run_info.get("mutation_window_read"))
                run_info["outcome"] = outcome
                if outcome != "pass":
                    return dict(result, outcome=outcome, reason=evidence)
                run_info["first_gameplay_divergence"] = evidence
            elif not complete(actual):
                run_info["outcome"] = "inconclusive"
                return dict(result, outcome="inconclusive", reason="missing checkpoint or seed hook")
            elif difference:
                run_info["outcome"] = "fail"
                return dict(result, outcome="fail")
            else:
                result["equivalent"] += 1
                run_info["seed_hook_calls"] = actual[-1][-1]
                run_info["seed_series_match"] = True
    return dict(result, outcome="pass")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["record", "verify", "synthetic"])
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--rom", type=Path)
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--timeout", type=int, choices=range(1, 301), metavar="1..300", default=180)
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "synthetic" if args.action == "synthetic" else args.fixture
            if not fixture or Path(__file__).resolve().parents[3] in fixture.resolve().parents:
                raise ValueError("choose a private fixture outside the checkout")
            result = run(args, fixture)
    except (OSError, ValueError, struct.error) as exc:
        result = {"outcome": "blocked", "reason": type(exc).__name__}
    print(json.dumps(result))
    return {"pass": 0, "fail": 1, "blocked": 2, "inconclusive": 3}[result["outcome"]]


if __name__ == "__main__":
    raise SystemExit(main())
