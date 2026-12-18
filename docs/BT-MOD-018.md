# BT-MOD-018A · Linux stabilization and replay feasibility

Review against `feature/mod-017-automated-asset-remaster` at `e154662321a6fd60e6f8aefc08a62fb3b8df497b`. Keep the owner's two stashes and separate artwork checkout untouched. Use the owner’s existing private build inputs. Keep ROMs, generated code, executable, private saves, logs, traces, recordings and art outside Git.

## Independent review disposition

[PR #1 review of 66d9ad8](https://github.com/kdals17/BattleTanx-Global-Assault-PC-Port/pull/1#issuecomment-7849551228) · December 18, 2026 remediation. **Draft. Linux RUNTIME-001 blocks merge pending physical verification.** The independent reviewer reports matching local crash stacks. Cloud verification covers source and synthetic processes only.

| Finding | Disposition | Remaining evidence |
| --- | --- | --- |
| H1 · Poll-dependent playback | Resolved in code, physical verification required | Compare the guest dispatch trace and active checkpoints on retail. Navigation is unasserted. |
| H2 · Insensitive campaign digest | Resolved in code, physical verification required | Three matching cold runs followed by a consumed steering change and a gameplay difference. |
| M1 · Seed hook | Physical verification required | Startup calls `func_8009DA34(osGetTime())`. Require the hook counter and matching seed series in retail. |
| M2 · Length | Deferred | Extend 90 active ticks to 1,800 only after retail equivalence and mutation pass. |
| M3 · Hung join | Resolved in code, physical verification required | Watchdog exit 74 is a failed close. Require all physical closes. |
| M4 · Timer lifecycle | Resolved | Pre-init and repeated joins tested. Stop only a joinable thread. |
| M5 · Windows RUNTIME-001 | Open, deferred | Windows lacks the Linux cancellation checks and overlay. Requires its own fix and physical verification. |
| L1 · MOD-017 evidence | Resolved in documentation | Uncontrolled observation only. Controlled measurements remain open. |
| L2 · QA scope | Resolved in documentation | Controller 0 only and independent turret disabled. |
| L3 · Idle wait | Resolved in documentation and PR | The idle message wait checks cancellation every 10 ms, adding periodic wakeups. |
| Rampart | Contract resolved, delivery blocked | Await independent source, validation and review. No asset work here. |

## RUNTIME-001 diagnosis

The supplied audit summary describes 20 historical SEGV_MAPERR events on November 29–30, 2026 and a recurring stack through `yield_self_1ms`, `func_8007A818`, `func_8007A0A0`, `func_8009D3A4`, `func_8009EEA0` and `run_thread_function`. The raw cores and audit file were unavailable in Cloud. The owner authorized proceeding from this secondary evidence and independent inspection.

- In [pinned recomp.cpp](https://github.com/N64Recomp/N64ModernRuntime/blob/cdf5abbd5026fef5c364c676e4667c45e42b6863/librecomp/src/recomp.cpp#L985-L1006) the host observes `exited`, signals graphics shutdown, joins the start, event, cleaner and save threads, then calls `munmap`. The default sequentially consistent store in `quit()` publishes cancellation. An acquire load can still read false immediately before a worker loses the mapping.
- [threads.cpp](https://github.com/N64Recomp/N64ModernRuntime/blob/cdf5abbd5026fef5c364c676e4667c45e42b6863/ultramodern/src/threads.cpp#L346-L371) joins only completed guests dequeued before the cleaner exits. The scheduler can still access the guest thread record after a yield or a translated function returns. The [detached timer](https://github.com/N64Recomp/N64ModernRuntime/blob/cdf5abbd5026fef5c364c676e4667c45e42b6863/ultramodern/src/timer.cpp#L69-L146) also dereferences guest timers. Both require ownership changes outside the four polling functions.
- [Project loops](../port/pc/recomp/runtime_patches.cpp) cover pending controller DMA (80098B40), scheduler state (800A1384), task completion followed by a copy (80079FF0), and two render-slot waits followed by a write (8007A818). Entry and post-yield checks unwind through the scheduler's termination exception. They prevent resuming translated callers after observed cancellation.
- [Linux build overlay](../port/pc/recomp/shutdown.cmake) verifies five exact file hashes and runs GNU patch against build-local copies. The pinned dependency checkout stays unchanged. A mutex serializes publishing guest handles and taking the remaining set. After the start thread and cleaner exit, wake suspended guests, interrupt message waits, skip post-exit scheduling and join all remaining guests before freeing their contexts. Wake the timer with a stop action, join it, release graphics shutdown and join event and save threads. Delay clearing current game identity until the users finish. Those joins establish the lifetime boundary. When the window closes, the first quit request arms a monotonic five-second watchdog. Repeated requests cannot reset it. Cancellation checks cover guest creation under the publication lock, dispatch, resumed waits and external messages. An idle wait wakes every 10 ms. A stalled join emits `BTGA_SHUTDOWN join_timeout` and exits 74 via `_Exit` without manual unmapping or further teardown. Pending saves can be lost. Normal completion stops the watchdog and reports `workers_joined` before unmapping.

### ROM-free verification

With the pinned runtime and its submodules available at `.deps/N64ModernRuntime`, run from the repository root on Linux x86-64 with a GNU-compatible linker, GNU patch and Python 3.

```bash
cmake -S port/pc -B build-018-qa -G Ninja -DCMAKE_BUILD_TYPE=Release -DBTGA_TEST_SHUTDOWN=ON
cmake --build build-018-qa --parallel 3
ctest --test-dir build-018-qa -V
python3 -m pytest -q
python3 tools/check_repository.py
```

Cases 0–19 run the four translated wait patches with active and suspended workers, stub graphics, real scheduling and actual memory mappings. Cases 10–19 hold a guest past the cleaner timeout and touch RDRAM. Cases 20–22 cover idle wait, cancelled scheduling and late creation. Require exit 0, `workers_joined` and synthetic host cleanup for all 23. The harness exercises timer joins before initialization and after teardown. Case 23 deliberately stalls a guest and must time out with 74, without premature unmapping or success markers. A passing negative test does not count as a successful close.

## Linux owner acceptance

Use the existing configured Bazzite checkout, pinned dependencies, authorized USA Rev 0 ROM and previously generated private sources. Start in a clean shell without online, replay or replacement overrides. Enter the build container with `distrobox enter battletanx-build`. Run the following in Bash. Stop on any failed check. A dirty checkout, wrong branch or differing local history requires separate reconciliation. Leave both stashes alone.

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
branch=feature/bt-mod-018-native-stabilization
test "$(git branch --show-current)" = "$branch" &&
  test -z "$(git status --porcelain)" &&
  git fetch origin "$branch" && git merge --ff-only FETCH_HEAD &&
  test "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)" && git rev-parse HEAD
umask 077
export BTGA_ROM="${BTGA_ROM:-$HOME/Downloads/BattleTanx - Global Assault (USA).z64}"
test -s "$BTGA_ROM" && test -f port/pc/recomp/generated/n_aspMain.cpp
mapping="$HOME/Projects/BattleTanx-Modernized/evaluation/wootbeer/BattleTanxGARecompiled-0.1.13-linux-x86_64/assets/gamecontrollerdb.txt"
if test -f "$mapping"; then export SDL_GAMECONTROLLERCONFIG_FILE="$mapping"; fi
cmake -S port/pc -B build-pc-rt64 -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DBTGA_BUILD_RECOMP=ON -DBTGA_BUILD_RUNTIME_PROBE=ON -DBTGA_BUILD_RT64=ON \
  -DBTGA_RT64_ROOT="${RT64_ROOT:-$PWD/.deps/rt64}" &&
  cmake --build build-pc-rt64 --target btga_runtime_probe --parallel 4
sha256sum build-pc-rt64/BattleTanxGA
python3 port/pc/scripts/shutdown_soak.py
```

Compare the printed revision with the draft PR head. The [interactive runner](../port/pc/scripts/shutdown_soak.py) uses a fresh private profile, the original geometry and a separate process for each close. Use the normal window close control at each requested scene. Type `yes` only after visually confirming the scene. Complete 7 title, 7 paused and 6 driving closes, **plus** one loading screen and one mission transition. A missed scene requires a repeat. Each process has a 15-minute outer limit. Keep the printed directory, logs, build hash and `results.jsonl` private. The latter records scene confirmation, exit status, ordered markers and approximate monotonic milliseconds from observing `window_close` to process exit.

All 22 must exit 0 without timeout, hang or crash. Require `window_close → renderer_begin → renderer_end → workers_joined → runtime_returned → controllers_closed → audio_closed → window_destroyed → sdl_quit → host_cleanup_complete`. The synthetic harness and bounded headless boot cannot satisfy this gate. On the **Bazzite host** use the directory printed by the runner.

```bash
read -r -p 'Private evidence directory > ' run
wc -l "$run/results.jsonl"
coredumpctl --since "@$(date -d "$(cat "$run/start")" +%s)" list BattleTanxGA
```

Require no new game cores. Unavailable journal access leaves the gate open. For failures retain the matching binary, local stack, last marker and timing. Never count exit 74 as a pass.

### Saves and original geometry

Back in the configured build shell, use a different persistent test directory. Start a new profile, save progress, close normally, then launch the same command a second time and load the saved profile. Verify the expected progress, controller inputs, both screen edges at 16:9 and 4:3, and mission-one objectives. Check exit status and cleanup after both launches.

```bash
private_run=$(mktemp -d "$HOME/bt018-retail.XXXXXX")
play_stock() {
  BTGA_DATA_DIR="$private_run/save" BTGA_SHUTDOWN_TRACE=1 BTGA_TEXTURE_PACK_ONLY=1 \
    BTGA_PRESENTATION_PRESET=vertical-slice build-pc-rt64/BattleTanxGA --play "$BTGA_ROM"
}
play_stock && play_stock
```

## Performance protocol

The independent review identified a private, uncontrolled MOD-017 capture on the same binary as MOD-016. It showed a lower 1% low, more gaps during active play and much higher system-wide CPU. Concurrent workload remains unknown. This observation motivates a rerun. It does not establish a texture lookup cost or a pack regression. Keep the raw values private. The [production report](MOD-017-ASSET-PRODUCTION.md#verification) separates it from the earlier boot check.

Use the same newly built binary and the same warmed mission-one route with original geometry. Close Blender, asset processors, capture and recording jobs first. Keep driver, power profile, HUD, settings, display mode, camera and start point fixed. Check 2560×1440 internal and output, 60 Hz target, 2× MSAA and stock 30 Hz gameplay. Leave replay disabled. Use F9 after gaining control and drive continuously through automatic stop. Then close normally.

```bash
private="${BTGA_PRIVATE_ROOT:-$HOME/Projects/BattleTanx-Modernized/private-original-assets}"
pack17="$private/MOD-017/pack"
pack16="$private/MOD-016/packs/geometry-ai"  # select the actual corresponding Geometry source
run_pack() {
  test -s "$1/rt64.json" || return 1
  local label=MOD-016
  if test "$1" = "$pack17"; then label=MOD-017; fi
  BTGA_DATA_DIR="$private_run/perf" BTGA_PRODUCTION_LABEL="$label" \
    BTGA_TEXTURE_PACK="$1" BTGA_BENCHMARK_SECONDS=60 \
    bash tools/modernized_local.sh play-remastered geometry original
}
run_pack "$pack17" && run_pack "$pack17"
# Use the two session folders printed by the launcher.
read -r -p 'First session directory > ' first
read -r -p 'Second session directory > ' second
python3 tools/modern_benchmark.py --qualify-pair "$first/summary.json" "$second/summary.json"
```

Owner acceptance requires **two distinct complete 60-second MOD-017 samples**, each at **55 FPS 1% low or higher**. The pair check requires different frame hashes, matching binary, revision, pack, settings, Geometry preset and original vehicle, with a loaded pack and registered bindings. It returns 0 on pass, 1 on a missed target and 3 for inconclusive evidence. Confirm matching routes and quiet conditions manually. Preserve all attempts and investigate any miss.

If degradation persists, alternate `run_pack "$pack16"` and `run_pack "$pack17"` on the same route. Collect at least three complete samples per pack and retain every attempt, including interrupted ones. Avoid rebuilding packs between runs. Compare the median and range of the three 1% lows, active and inactive p99, gap timestamps, CPU use and failed submissions. Confirm binary hash equality, distinct pack identities and runtime registration. If results overlap or routes differ, leave attribution open. Lookup counts alone cannot establish causality.

[Benchmark format 4](../tools/modern_benchmark.py) records elapsed first-to-last visible present time without rounding. Gaps over 20 ms use microseconds relative to the first visible present, with both activity flags. Durations are attributed to the starting frame. Percentiles use nearest rank. The 1% low is the reciprocal of the mean slowest 1% of intervals. CPU measures the game PID's user and kernel time inside the frame window, where one saturated core is 100%. A wrapper that does not exec the measured binary can leave CPU unavailable. Pack identity hashes the database plus relative names and contents of DDS/PNG files, including unused files. Checkout revision is recorded separately from binary SHA-256.

Qualification requires a complete automatic 60-second sample, 90% active play and mission-one coverage, 29–31 measured active updates/s, the requested output and MSAA, identity, process coverage, clean shutdown and no failed submissions or tracked renderer/pack errors. These tolerances are screening rules. The target is **at least 55 FPS 1% low**. Inspect the JSON checks even if the process exits 0. Keep raw traces local.

## Replay feasibility gate

From the same build shell, use the private directory created above. Record offline with one controller or keyboard, enter Campaign mission one and drive continuously for 90 active updates. Avoid overlay interaction. The process requests normal shutdown. Leave input alone during verification.

```bash
fixture="$private_run/route-01"
args=(--binary build-pc-rt64/BattleTanxGA --rom "$BTGA_ROM" --fixture "$fixture")
python3 port/pc/scripts/campaign_qa.py record "${args[@]}" &&
  python3 port/pc/scripts/campaign_qa.py verify "${args[@]}"
```

- [Guest dispatch](../src/code/unknown/8009D270.c) reaches `func_80079FF0` before selecting the front end or `func_8009C524`. Menus bypass the gameplay hook. Navigation and inactive loading are unasserted setup. Extra setup updates replay neutral input. The [mission gate](../port/pc/src/campaign_presentation.cpp) requires active mode, one human and player, the campaign flag and agreement between the installed level and the first playable configuration in the progress table.
- QA covers **controller 0 only**, with `mod_independent_turret = false`. Sample once per guest dispatch and reuse the same values across reads. In v2 `qa.inputs`, each row holds phase (0 setup, 1 active), phase tick, buttons and X/Y float bits. Inspect `qa.trace` for gameplay dispatch flag, setup count, active tick, cumulative host polls and cumulative active controller reads at update entry. Poll cadence is diagnostic. The first active mission update always starts tick 1.
- The [runner](../port/pc/scripts/campaign_qa.py) uses a fresh isolated save per child and rejects stale versions, changed inputs, changed checkpoints or a different binary. Keep the fixture outside Git. Do not regenerate expected results to clear a mismatch. The separate online replay probe is unchanged. The existing synthetic 30 Hz clock and seed 18001 apply in QA. Check `qa.states` for tick, combined digest, tasks, objects, player, seed, clock, campaign, player headers, team and seed-hook count. The campaign digest covers progress, kills, level, team and AI counts, retries, pending transition and unit statuses. It does not cover all script memory.
- Require **three equivalent cold starts** with all 90 checkpoints, positive hook counts, `seed_series_match` and cleanup. Inspect `first_divergence` on failure. A fourth run automatically reverses steering relative to the recorded sign at full magnitude for ticks 30–37 in a temporary copy. Require an observed controller read in that interval, no divergence before consumption, and a subsequent or same-tick change in objects, player, campaign, headers or team. A seed or clock change alone fails. Confirm `equivalent=3`, `first_gameplay_divergence` and overall `pass`.
- Limits are 9,000 setup dispatches, 90 active ticks, 30 seconds without progress and 180 seconds overall per child by default. Exit 0 means the named assertion passed, 1 failed, 2 blocked and 3 inconclusive. Missing seed, lost activity, input timing or a stalled run cannot qualify. A successful recording alone proves no determinism. This is about three seconds of play. The synthetic test varies menu duration, host polls and reads per tick, mutates steering and checks a Controller Pak round trip. Retail timing, save support and broader determinism remain unverified.

## Asset boundary

See the [Rampart delivery contract](BT-MOD-018-RAMPART.md). Keep authoring and validation in the independent lab. No generation or integration is authorized here.
