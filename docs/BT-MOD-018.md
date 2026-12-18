# BT-MOD-018 · Linux stabilization and replay feasibility

Review against `feature/mod-017-automated-asset-remaster` at `e154662321a6fd60e6f8aefc08a62fb3b8df497b`. Keep the owner's two stashes and separate artwork checkout untouched. Use the owner’s existing private build inputs. Keep ROMs, generated code, executable, private saves, logs, traces, recordings and art outside Git.

## RUNTIME-001 diagnosis

The supplied audit summary describes 20 historical SEGV_MAPERR events on November 29–30, 2026 and a recurring stack through `yield_self_1ms`, `func_8007A818`, `func_8007A0A0`, `func_8009D3A4`, `func_8009EEA0` and `run_thread_function`. The raw cores and audit file were unavailable in Cloud. The owner authorized proceeding from this secondary evidence and independent inspection.

- In [pinned recomp.cpp](https://github.com/N64Recomp/N64ModernRuntime/blob/cdf5abbd5026fef5c364c676e4667c45e42b6863/librecomp/src/recomp.cpp#L985-L1006) the host observes `exited`, signals graphics shutdown, joins the start, event, cleaner and save threads, then calls `munmap`. The default sequentially consistent store in `quit()` publishes cancellation. An acquire load can still read false immediately before a worker loses the mapping.
- [threads.cpp](https://github.com/N64Recomp/N64ModernRuntime/blob/cdf5abbd5026fef5c364c676e4667c45e42b6863/ultramodern/src/threads.cpp#L346-L371) joins only completed guests dequeued before the cleaner exits. The scheduler can still access the guest thread record after a yield or a translated function returns. The [detached timer](https://github.com/N64Recomp/N64ModernRuntime/blob/cdf5abbd5026fef5c364c676e4667c45e42b6863/ultramodern/src/timer.cpp#L69-L146) also dereferences guest timers. Both require ownership changes outside the four polling functions.
- [Project loops](../port/pc/recomp/runtime_patches.cpp) cover pending controller DMA (80098B40), scheduler state (800A1384), task completion followed by a copy (80079FF0), and two render-slot waits followed by a write (8007A818). Entry and post-yield checks unwind through the scheduler's termination exception. They prevent resuming translated callers after observed cancellation.
- [Linux build overlay](../port/pc/recomp/shutdown.cmake) verifies four exact file hashes and runs GNU patch against build-local copies. The pinned dependency checkout stays unchanged. A mutex serializes publishing guest handles and taking the remaining set. After the start thread and cleaner exit, wake suspended guests, interrupt message waits, skip post-exit scheduling and join all remaining guests before freeing their contexts. Wake the timer with a stop action, join it, release graphics shutdown and join event and save threads. Delay clearing current game identity until the users finish. Those joins establish the lifetime boundary. A non-cooperative guest could still stall teardown. A timeout is a failed run, never permission to free live memory.

### ROM-free verification

With the pinned runtime and its submodules available at `.deps/N64ModernRuntime`, run from the repository root on Linux x86-64 with a GNU-compatible linker, GNU patch and Python 3.

```bash
cmake -S port/pc -B build-018-qa -G Ninja -DCMAKE_BUILD_TYPE=Release -DBTGA_TEST_SHUTDOWN=ON
cmake --build build-018-qa --parallel 3
ctest --test-dir build-018-qa -V
python3 -m pytest -q
python3 tools/check_repository.py
```

Each shutdown case starts a fresh host with a stub renderer and synthetic guest entry, an active and a suspended worker, and either an idle timer or a long deadline. Cases 10–19 force the guest to touch memory 30 ms after observing exit, beyond the cleaner's 10 ms wait. Require exit 0, `BTGA_SHUTDOWN workers_joined` and `SYNTHETIC_SHUTDOWN host_cleanup_complete` in all 20. These exercise real mapping and unmapping. SDL, RT64 and retail logic need separate acceptance.

### Owner shutdown soak

From the configured Bazzite checkout on this branch, enter `battletanx-build`, confirm `git rev-parse HEAD` and rebuild with `bash tools/modernized_local.sh build`. Ensure Release configuration. Use an isolated data directory, no replay environment, and the owner’s verified local ROM. Record a start time for `coredumpctl`. Run this block in Bash. For each prompt, reach the named scene, check it visually and close the window normally. Stop if a requested scene cannot be reached.

```bash
(
  set -eu
  umask 077
  run=$(mktemp -d "$HOME/bt018-soak.XXXXXX")
  echo "Private evidence $run"
  date --iso-8601=seconds > "$run/start"
  for i in {1..20}; do
    scene=title
    if (( i > 7 )); then scene=pause; fi
    if (( i > 14 )); then scene=driving; fi
    echo "Cycle $i of 20. Close during $scene"
    log="$run/$i-$scene.log"
    status=0
    BTGA_DATA_DIR="$run/profile" BTGA_SHUTDOWN_TRACE=1 BTGA_ALLOW_BUILTIN_MAPPING=1 \
      timeout -k 5s 300s bash tools/modernized_local.sh play >"$log" 2>&1 || status=$?
    printf '%s %s %s\n' "$i" "$scene" "$status" | tee -a "$run/results"
    test "$status" = 0
    for marker in window_close workers_joined runtime_returned host_cleanup_complete; do
      grep -qx "BTGA_SHUTDOWN $marker" "$log"
    done
  done
)
```

On the host check `coredumpctl --since TIME list BattleTanxGA` using the saved start time. Require 7 title, 7 paused and 6 active closes, all confirmed, with no new segmentation faults. Keep any failing binary, matching stack and last markers locally. The bounded headless boot path uses `_Exit` and cannot satisfy this gate.

## Performance protocol

Use the same newly built binary and the same warmed mission-one route with original geometry. Close Blender, asset processors, capture and recording jobs first. Keep driver, power profile, HUD, settings, display mode, camera and start point fixed. Check 2560×1440 internal and output, 60 Hz target, 2× MSAA and stock 30 Hz gameplay. Leave replay disabled. Use F9 after gaining control and drive continuously through automatic stop. Then close normally.

```bash
private="${BTGA_PRIVATE_ROOT:-$HOME/Projects/BattleTanx-Modernized/private-original-assets}"
pack17="$private/MOD-017/pack"
pack16="$private/MOD-016/packs/geometry-ai"  # select the actual corresponding Geometry source
run_pack() {
  test -s "$1/rt64.json" || return 1
  BTGA_TEXTURE_PACK="$1" BTGA_BENCHMARK_SECONDS=60 bash tools/modernized_local.sh play-remastered geometry original
}
run_pack "$pack17"
```

Repeat a low result. If sustained, alternate `run_pack "$pack16"` and `run_pack "$pack17"` on the same route. Collect at least three complete samples per pack and retain every attempt, including interrupted ones. Avoid rebuilding packs between runs. Compare the median and range of the three 1% lows, active and inactive p99, gap timestamps, CPU use and failed submissions. Confirm binary hash equality, distinct pack identities and runtime registration. If results overlap or routes differ, leave attribution open. Lookup counts alone cannot establish causality.

[Benchmark format 4](../tools/modern_benchmark.py) records elapsed first-to-last visible present time without rounding. Gaps over 20 ms use microseconds relative to the first visible present, with both activity flags. Durations are attributed to the starting frame. Percentiles use nearest rank. The 1% low is the reciprocal of the mean slowest 1% of intervals. CPU measures the game PID's user and kernel time inside the frame window, where one saturated core is 100%. A wrapper that does not exec the measured binary can leave CPU unavailable. Pack identity hashes the database plus relative names and contents of DDS/PNG files, including unused files. Checkout revision is recorded separately from binary SHA-256.

Qualification requires a complete automatic 60-second sample, 90% active play and mission-one coverage, 29–31 measured active updates/s, the requested output and MSAA, identity, process coverage, clean shutdown and no failed submissions or tracked renderer/pack errors. These tolerances are screening rules. The target is **at least 55 FPS 1% low**. Inspect the JSON checks even if the process exits 0. Keep raw traces local. The only archived 51.59 low here is the earlier MOD-016 capture (59.89 mean, two inactive gaps, worst 81.66 ms). [MOD-017](MOD-017-ASSET-PRODUCTION.md) reports a five-second boot and failed interactive initialization. There is no controlled MOD-017 regression measurement in that report.

## Replay feasibility gate

Run on the same offline Linux build with no other players or overlay interactions. Set `BTGA_ROM` to the private USA Rev 0 path. Choose a fresh external directory. For record, navigate into Campaign mission one using controller one or keyboard, then drive for 90 active updates. The runtime requests normal shutdown. Verify supplies input automatically.

```bash
fixture="$HOME/bt018-private/route-01"
args=(--binary build-pc-rt64/BattleTanxGA --rom "${BTGA_ROM:?Set the local ROM path}" --fixture "$fixture")
python3 port/pc/scripts/campaign_qa.py record "${args[@]}"
python3 port/pc/scripts/campaign_qa.py verify "${args[@]}"
```

The [runner](../port/pc/scripts/campaign_qa.py) creates a new temporary `BTGA_DATA_DIR` for each process. It stores only the v1 manifest, inputs and state rows in the private fixture. Same binary SHA-256, verified game edition, fresh save, fixed 30 Hz clock, seed 18001 and preset are required. No independent turret axis is recorded, so that option is disabled only in QA. The existing online-only single-tick `BTGA_REPLAY_EQUIVALENCE_PROBE` stays separate. Campaign QA uses its begin/end hooks, existing time and seed hooks, `poll_input`, `get_input` and `gameplay_state_digests`.

Input rows hold the translated update index, poll index, buttons and exact X/Y float bits. Checkpoints cover every active update and every fifteenth other update. Compare the first differing sampled tick, poll, combined digest, tasks, objects, player, random seed and clock. A match is scoped to those fields. Limit each run to 9,000 updates, 18,000 polls or samples, 30 seconds without progress and 180 seconds overall by default. A stalled child gets termination and a bounded kill fallback. A forced stop cannot pass.

Exit 0 means the named assertion passed. Exit 1 means failure, 2 blocked prerequisites, 3 inconclusive evidence. A recording alone proves no determinism. Require **three equivalent cold replays** before extending scope. Investigate divergence before changing a baseline. The synthetic CTest exercises the same transport, alterations at tick 30 and a fresh Controller Pak disk round-trip. Retail save acceptance still requires saving a new profile in an isolated owner directory, closing cleanly and reopening that same directory to confirm progress.

## Asset boundary

See [Rampart MBT-9 delivery and acceptance](BT-MOD-018-RAMPART.md). The independent asset lab owns authoring. Runtime integration stays gated on reviewed delivery.
