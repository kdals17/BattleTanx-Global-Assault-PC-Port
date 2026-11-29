#!/usr/bin/env bash
# Owner-side helper. Run in the existing checkout on Bazzite or in battletanx-build.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project_root="${BTGA_PROJECT_ROOT:-$HOME/Projects/BattleTanx-Modernized}"
private_root="${BTGA_PRIVATE_ROOT:-$project_root/private-original-assets}"
archive_root="${BTGA_ARCHIVE_ROOT:-$project_root/browsertanx-reference}"
rom_path="${BTGA_ROM:-$HOME/Downloads/BattleTanx - Global Assault (USA).z64}"
mapping_path="${BTGA_CONTROLLER_MAPPING_FILE:-$project_root/evaluation/wootbeer/BattleTanxGARecompiled-0.1.13-linux-x86_64/assets/gamecontrollerdb.txt}"
blender_command=(flatpak run org.blender.Blender)

cd "$repo_root"
case "${1:-}" in
    sync)
        git fetch origin feature/mod-003-modernization-infrastructure
        git merge --ff-only origin/feature/mod-003-modernization-infrastructure
        ;;
    extract)
        test -f "$rom_path" || { printf 'Missing local ROM: %s\n' "$rom_path" >&2; exit 1; }
        mkdir -p "$private_root"
        python3 tools/verify_rom.py "$rom_path"
        python3 tools/extract_resources.py "$rom_path" --output "$private_root/extracted"
        ;;
    export)
        model_name="${2:-M1A1}"
        output="$private_root/models/$model_name"
        python3 tools/export_tank_model.py "$private_root/extracted" --model "$model_name" --output "$output"
        python3 tools/model_replacement_diagnostic.py "$output/$model_name.json" --output "$output/replacement-diagnostic.json"
        ;;
    batch)
        python3 tools/batch_vehicle_export.py "$private_root/extracted" --output "$private_root/models" --blender
        ;;
    controller)
        mkdir -p "$project_root/diagnostics"
        python3 tools/controller_diagnostic.py --mapping-file "$mapping_path" \
            --output "$project_root/diagnostics/controllers.json"
        ;;
    validate-demo)
        python3 tools/validate_visual_replacement.py assets/demo/scout-01.json assets/demo/scout-01.glb \
            --output "$project_root/diagnostics/scout-01-preflight.json"
        ;;
    blender)
        model_name="${2:-M1A1}"
        output="$private_root/models/$model_name"
        "${blender_command[@]}" --background --python tools/blender_inspect_tank.py -- \
            --input "$output/$model_name.obj" --output "$output/$model_name-inspection.blend" \
            --glb "$output/$model_name-original-reference.glb" \
            --preview "$output/$model_name-solid.png" \
            --textured-preview "$output/$model_name-textured.png"
        ;;
    demo)
        "${blender_command[@]}" --background --python tools/create_demo_tank.py -- \
            --output "$project_root/independent-art/scout-01"
        ;;
    build)
        cmake --build build-pc-rt64 --target btga_runtime_probe --parallel 4
        ;;
    play)
        test -f "$rom_path" || { printf 'Missing local ROM: %s\n' "$rom_path" >&2; exit 1; }
        test -f "$mapping_path" || { printf 'Missing SDL2 mapping file: %s\n' "$mapping_path" >&2; exit 1; }
        export SDL_GAMECONTROLLERCONFIG_FILE="$mapping_path"
        if command -v mangohud >/dev/null 2>&1; then
            exec mangohud ./build-pc-rt64/BattleTanxGA --play "$rom_path"
        fi
        exec ./build-pc-rt64/BattleTanxGA --play "$rom_path"
        ;;
    archive)
        mkdir -p "$archive_root/01-models" "$archive_root/12-technical-research" "$archive_root/13-handoff-documents"
        cp -u assets/demo/scout-01.glb assets/demo/scout-01.png assets/demo/scout-01.json "$archive_root/01-models/"
        cp -u docs/MOD-002-MODEL-PIPELINE.md docs/MOD-003-MODERNIZATION.md "$archive_root/12-technical-research/"
        cp -u docs/MOD-003-BROWSERTANX-REFERENCE.md "$archive_root/04-gameplay-mechanics/"
        cp -u docs/MOD-001-CLOSEOUT.md "$archive_root/13-handoff-documents/"
        ;;
    *)
        printf 'Usage: %s {sync|extract|export [NAME]|batch|blender [NAME]|demo|controller|validate-demo|build|play|archive}\n' "$0" >&2
        exit 2
        ;;
esac
