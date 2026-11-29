# MOD-008 native render stability

## Evidence and corrections

MOD-007 original mode looked normal. Descriptor mode drew original-looking geometry, reached the first mission and faulted. The zero-delay capture proves descriptor selection and later animated model transforms. Its single queue sample is compatible with the bounded sampling interval and does not locate the fault. Relocated mode faulted before its delayed model capture produced records. Neither log includes the failing instruction or thread. The neutral wedge distortion is a separate observation. The similar original and replacement bounds do not justify a scale change.

The recovered descriptor layout is 16 bytes. It has a LOD table pointer at offset zero, bounds in the next two words, and the LOD mode/count byte at offset 12. A descriptor is read on the CPU during `func_800AE184`. The render queue keeps the selected geometry/state pointers and a converted model-view matrix. It does not retain the descriptor itself. The descriptor-only control now validates the slot, source span and LOD/part table ranges before copying, and scopes any substituted argument to the translated call. Invalid inputs use the original descriptor.

Authored and relocated modes now enter `func_800AE184` with the original descriptor and route only its geometry argument at `func_8007B0E4`. Stock LOD selection, component transforms, material references, texture references, prefix building and queue sorting still run. For an authored hull, the first reference gets the new geometry and later references get an empty display list, with their state calls preserved. Ambiguous shared geometry addresses fall back before routing. Relocated mode keeps each original reference and routes to its validated rebased copy. Routed pointers are sign-extended for N64Recomp, confined to the eligible model call and checked against the live bank before each use.

An arena reservation now checks the actual active bank and cursor from the game word before writing. It rejects invalid bank/cursor values or a reservation crossing the 0x10000-byte bank and preserves the neighboring bytes in that word. The allocator adds eight-byte slots from the start of the bank. Reservation is performed during the serialized draw call and uses the same cursor as the game's allocator. It publishes that cursor only after the entire route validates, so a declined substitution leaves the original allocator budget available. This removes the host-initiated recompiled allocator call and temporary model argument from the geometry paths. Staged layout metadata is private to the adapter and is never passed to the translated draw or RT64 in those paths. The cache is keyed by RDRAM instance, generation, bank and model.

The graphics thread in pinned N64ModernRuntime emits SP completion early, interprets via `send_dl`, then signals DP completion. RT64 copies vertices during interpretation. Hull command and vertex bytes use the existing graphics arena and bank rotation. The supplied CPU logs do not establish whether the GPU path had a stale buffer, whether queue instrumentation contributed to either crash, or whether the visual artifact came from state, intersection or projection. This milestone hardens known boundaries and changes the submission path. A failing native stack or a successful physical comparison is still needed to close the crashes.

## Build and physical check

If a MOD-007 core exists, collect its stack with the matching old executable before rebuilding. See the core procedure below.

```bash
cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship"
git fetch origin
git switch --track origin/feature/mod-008-native-render-stability
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh build
'
```

Launch the following one at a time in the Bazzite terminal. Play the same first-mission segment after each launch. Each helper prints the exit status and log path. Stop at the first crash and debug that exact mode and capture profile.

```bash
bash tools/modernized_local.sh compare-hull original none
bash tools/modernized_local.sh compare-hull descriptor none
BTGA_MODEL_CAPTURE_DELAY=0 bash tools/modernized_local.sh compare-hull descriptor both
bash tools/modernized_local.sh analyze-hull descriptor both
BTGA_MODEL_CAPTURE_DELAY=0 bash tools/modernized_local.sh compare-hull relocated both
bash tools/modernized_local.sh analyze-hull relocated both
BTGA_MODEL_CAPTURE_DELAY=0 bash tools/modernized_local.sh compare-hull neutral both
bash tools/modernized_local.sh analyze-hull neutral both
```

`original none` does no replacement, model capture or queue capture work. If `descriptor none` succeeds and `descriptor both` faults, run `descriptor draw` and `descriptor queue` separately to identify the contributing instrumentation. `inherited` keeps the same authored geometry with the neutral override disabled. A successful selection appears as `replacement_model` for descriptor mode or `routed_arena` for geometry modes in model capture. Require a matching `BTGA_QUEUE` record before attributing a visual result to geometry submission. The relocated mode can decline unsupported retail lists. Check the reported fallback reason and compare its queue evidence before drawing conclusions.

Logs and JSON files live in `~/Projects/BattleTanx-Modernized/diagnostics/` with the prefix `M1A1-mod008-MODE-PROFILE`. Draw profiles produce a `-capture.jsonl` and the analyzer writes `-summary.json`. A missing or header-only capture writes `empty_capture` and exits with status 2. Repeated runs move the previous files into a sibling backup directory, so a crash before the writer starts cannot present an earlier capture as current. A queue-only profile writes its bounded `BTGA_QUEUE` records directly into the log. Draw capture requires the existing local M1A1 replacement diagnostic manifest. The none and queue profiles launch without it.

## Debugger launch and existing cores

Use the graphical Bazzite session and enter the same build container to get the corresponding runtime libraries and GDB. If GDB is missing in the container, install it with `sudo apt-get install gdb` there. Run one of these launches with the failing mode and profile substituted.

```bash
distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  bash tools/modernized_local.sh build-debug
'

distrobox enter battletanx-build -- bash -lc '
  cd "$HOME/Projects/BattleTanx-Modernized/evaluation/ghostship" &&
  BTGA_MODEL_CAPTURE_DELAY=0 bash tools/modernized_local.sh debug-hull descriptor none
'
```

`build-debug` configures the existing native build as RelWithDebInfo. `debug-hull` uses GDB without MangoHud, records the stopped thread, its stack up to 32 frames and symbol/source information for the faulting instruction. Its output goes to the corresponding `-gdb.log`. If it faults only under the ordinary launch, use the host core workflow with the matching ordinary executable.

On the Bazzite host, use the PID from the local coredump list and a private scratch directory. If `coredumpctl info` says the core is missing, use the debugger launch above.

```bash
coredumpctl --no-pager list BattleTanxGA
read -r -p 'PID of the matching crash: ' crash_pid
coredumpctl --no-pager info "$crash_pid"
mkdir -p "$HOME/Projects/BattleTanx-Modernized/diagnostics"
core_dir="$(mktemp -d "$HOME/Projects/BattleTanx-Modernized/diagnostics/core-mod008.XXXXXX")"
coredumpctl dump "$crash_pid" --output="$core_dir/game.core"
```

Use the executable from that crash, preserved before any rebuild. In the Distrobox run the following using the actual executable and core paths printed or selected above.

```bash
gdb -nx -batch -iex 'set auto-load off' -iex 'set debuginfod enabled off' \
  -ex 'set print elements 16' -ex 'info threads' -ex 'bt 32' \
  -ex 'info symbol $pc' -ex 'info line *$pc' \
  /absolute/path/to/matching/BattleTanxGA /absolute/path/to/game.core \
  2>&1 | tee "$HOME/Projects/BattleTanx-Modernized/diagnostics/M1A1-existing-core-backtrace.log"
```

Share the small text backtrace, the mode/profile and the exit status. Keep the core and ROM local.
