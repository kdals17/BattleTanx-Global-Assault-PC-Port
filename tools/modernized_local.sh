#!/usr/bin/env bash
# Owner-side helper. Run in the existing checkout on Bazzite or in battletanx-build.
set -euo pipefail
umask 077

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project_root="${BTGA_PROJECT_ROOT:-$HOME/Projects/BattleTanx-Modernized}"
private_root="${BTGA_PRIVATE_ROOT:-$project_root/private-original-assets}"
archive_root="${BTGA_ARCHIVE_ROOT:-$project_root/browsertanx-reference}"
diagnostics_root="${BTGA_DIAGNOSTICS_ROOT:-$project_root/diagnostics}"
rom_path="${BTGA_ROM:-$HOME/Downloads/BattleTanx - Global Assault (USA).z64}"
mapping_path="${BTGA_CONTROLLER_MAPPING_FILE:-$project_root/evaluation/wootbeer/BattleTanxGARecompiled-0.1.13-linux-x86_64/assets/gamecontrollerdb.txt}"
blender_command=(flatpak run org.blender.Blender)
if command -v blender >/dev/null 2>&1; then blender_command=(blender); fi
alpha_private="$private_root/MOD-011"
prior_private="$private_root/MOD-012"
advanced_private="$private_root/MOD-013"
remaster_private="$private_root/MOD-014"
slice_private="$private_root/MOD-015"
geometry_private="$private_root/MOD-016"
production_private="$private_root/MOD-017"
shared_asset_lab="${BTGA_SHARED_ASSET_LAB:-$HOME/Projects/Tripo-Asset-Lab}"

select_profile() {
    case "$1" in
        geometry) preset=geometry; native_preset=vertical-slice; quality=geometry ;;
        slice|vertical-slice) preset=slice; native_preset=vertical-slice; quality=vertical-slice ;;
        remastered|modern) preset=remastered; native_preset=material-remastered; quality=material-remastered ;;
        ultra) preset=ultra; native_preset=ultra; quality=ultra ;;
        conservative|enhanced) preset=conservative; native_preset=enhanced; quality=enhanced ;;
        performance|balanced) preset=performance; native_preset=performance; quality=balanced ;;
        original) preset=original; native_preset=original; quality=original ;;
        *) printf 'Expected geometry, slice, remastered, ultra, conservative, performance or original.\n' >&2; exit 2 ;;
    esac
    profile="$preset"
    neural_directory="${BTGA_REALESRGAN_ROOT:-}"
    if [[ -z "$neural_directory" && -x "$HOME/.local/share/btga-realesrgan/20220424/realesrgan-ncnn-vulkan" ]]; then
        neural_directory="$HOME/.local/share/btga-realesrgan/20220424"
    fi
    if [[ "${BTGA_NEURAL:-1}" == 0 || "$preset" == original || "$preset" == performance ||
          ( "$preset" == slice && "${BTGA_NEURAL:-0}" != 1 ) ]]; then
        neural_directory=""
    fi
    if [[ -n "$neural_directory" ]]; then profile="$profile-ai"; fi
    local revision="$remaster_private"
    if [[ "$preset" == slice ]]; then revision="$slice_private"; fi
    if [[ "$preset" == geometry ]]; then revision="$geometry_private"; fi
    output="$revision/packs/$profile"
    report="$revision/reviews/$profile"
}


resolve_pack() {
    if [[ "$preset" == original ]]; then return; fi
    if [[ -n "${BTGA_TEXTURE_PACK:-}" ]]; then
        output="$BTGA_TEXTURE_PACK"
        local manifest="${BTGA_REMASTER_MANIFEST:-}"
        report="${manifest%/transformations.json}"
        profile=override
    elif [[ ! -f "$output/rt64.json" && ( "$preset" == slice || "$preset" == geometry ) ]]; then
        local previous=remastered
        if [[ "$profile" == *-ai ||
              ! -f "$remaster_private/packs/$previous/rt64.json" ]]; then previous=remastered-ai; fi
        if [[ -f "$remaster_private/packs/$previous/rt64.json" ]]; then
            output="$remaster_private/packs/$previous"
            report="$remaster_private/reviews/$previous"
            profile="MOD-014/$previous"
        fi
    elif [[ ! -f "$output/rt64.json" && ( "$preset" == conservative || "$preset" == performance ) ]]; then
        local old_profile="$quality"
        if [[ "$profile" == conservative-ai ]]; then old_profile=enhanced-ai; fi
        if [[ -f "$advanced_private/packs/$old_profile/rt64.json" ]]; then
            output="$advanced_private/packs/$old_profile"
            report="$advanced_private/reviews/$old_profile"
            profile="MOD-013/$old_profile"
        elif [[ -f "$prior_private/packs/$quality/rt64.json" ]]; then
            output="$prior_private/packs/$quality"
            report="$prior_private/reviews/$quality"
            profile="MOD-012/$quality"
        fi
    fi
}

cd "$repo_root"
case "${1:-}" in
    sync)
        if [[ "$(git branch --show-current)" != feature/mod-016-geometry-modernization ]]; then
            printf 'Switch to feature/mod-016-geometry-modernization before syncing.\n' >&2
            exit 1
        fi
        git fetch origin feature/mod-016-geometry-modernization
        git merge --ff-only FETCH_HEAD
        ;;
    play-remastered|play-modern)
        select_profile "${2:-geometry}"
        test -f "$rom_path" || { printf 'Missing local ROM: %s\n' "$rom_path" >&2; exit 1; }
        test -x build-pc-rt64/BattleTanxGA || { printf 'Build the native game first.\n' >&2; exit 1; }
        mkdir -p "$diagnostics_root"
        milestone=MOD-016
        if [[ "${BTGA_PRODUCTION_LABEL:-}" == MOD-017 ]]; then milestone=MOD-017; fi
        run="$(mktemp -d "$diagnostics_root/$milestone-$preset.XXXXXX")"
        unset BTGA_REPLACEMENT_HULL BTGA_REPLACEMENT_MATERIAL BTGA_REPLACEMENT_CONTROL \
            BTGA_REPLACEMENT_VEHICLE BTGA_REPLACEMENT_COMPONENTS BTGA_HULL_COMPARISON \
            BTGA_MODEL_CAPTURE_PATH
        export BTGA_PRESENTATION_PRESET="$native_preset"
        export BTGA_FRAME_TRACE="$run/frames.csv"
        export BTGA_BENCHMARK_LABEL="$milestone"
        export BTGA_BENCHMARK_BINARY="$repo_root/build-pc-rt64/BattleTanxGA"
        capture_revision="$geometry_private"
        if [[ "$milestone" == MOD-017 ]]; then capture_revision="$production_private"; fi
        export BTGA_PRIVATE_TEXTURE_DUMP="$capture_revision/texture-captures/${run##*/}"
        export BTGA_TEXTURE_USAGE_PATH="$capture_revision/texture-usage/${run##*/}.json"
        export BTGA_BENCHMARK_SECONDS="${BTGA_BENCHMARK_SECONDS:-60}"
        if [[ ! "$BTGA_BENCHMARK_SECONDS" =~ ^(0|[1-9][0-9]{0,3})$ ]] || (( BTGA_BENCHMARK_SECONDS > 3600 )); then
            printf 'BTGA_BENCHMARK_SECONDS must be between 0 and 3600.\n' >&2
            exit 2
        fi
        export BTGA_SHUTDOWN_TRACE=1
        export BTGA_ALLOW_BUILTIN_MAPPING=1
        export MANGOHUD_CONFIG="${MANGOHUD_CONFIG:+$MANGOHUD_CONFIG,}fps_limit=0,permit_upload=0"
        export BTGA_QUEUE_CAPTURE=0 BTGA_REPLACEMENT_DIAGNOSTICS=0
        export BTGA_TEXTURE_PACK_ONLY=1
        vehicle="${3:-original}"
        if [[ "$quality" == original && "$vehicle" != original ]]; then
            printf 'Choose the geometry preset for a vehicle showcase.\n' >&2
            exit 2
        fi
        case "$vehicle" in
            original) ;;
            breakwater) export BTGA_REPLACEMENT_VEHICLE="$repo_root/assets/modernized/breakwater-native" ;;
            imported) export BTGA_REPLACEMENT_VEHICLE="${BTGA_ARTWORK_PACKAGE:-$project_root/independent-art/imported/current}" ;;
            *) printf 'Expected original, breakwater or imported vehicle.\n' >&2; exit 2 ;;
        esac
        if [[ "$vehicle" != original ]]; then
            build-pc-rt64/BattleTanxGA --validate-vehicle "$BTGA_REPLACEMENT_VEHICLE"
            export BTGA_REPLACEMENT_MATERIAL=neutral BTGA_REPLACEMENT_COMPONENTS=all
        fi
        resolve_pack
        if [[ "$quality" == original ]]; then
            unset BTGA_TEXTURE_PACK BTGA_REMASTER_MANIFEST
        elif [[ "$profile" == override || -f "$output/rt64.json" ]]; then
            export BTGA_TEXTURE_PACK="$output"
            if [[ -n "$report" ]]; then export BTGA_REMASTER_MANIFEST="$report/transformations.json"; fi
            printf 'Texture pack %s (%s).\n' "$profile" "$output"
        else
            unset BTGA_REMASTER_MANIFEST
            printf 'Using original textures. Run remaster-textures %s to build the %s pack.\n' "$preset" "$profile"
        fi
        printf 'Choose Campaign and start mission one. Press F9 once to arm the benchmark.\n'
        if [[ "$BTGA_BENCHMARK_SECONDS" == 0 ]]; then
            printf 'Manual mode. Press F9 again to finish the capture.\n'
        else
            printf 'Fixed duration is %s seconds. Keep playing until the terminal reports automatic completion.\n' "$BTGA_BENCHMARK_SECONDS"
        fi
        printf 'F8 toggles private texture capture. Session folder: %s\n' "$run"
        exec python3 tools/modern_benchmark.py "$run" "$preset" "$vehicle" \
            bash "$repo_root/tools/modernized_local.sh" play
        ;;
    prepare-production)
        source_args=()
        select_profile geometry
        if [[ -n "${BTGA_PRODUCTION_SOURCE_PACK:-}" || -n "${BTGA_PRODUCTION_SOURCE_MANIFEST:-}" ]]; then
            source_args=(--source-pack "${BTGA_PRODUCTION_SOURCE_PACK:?Set BTGA_PRODUCTION_SOURCE_PACK}" \
                         --source-manifest "${BTGA_PRODUCTION_SOURCE_MANIFEST:?Set BTGA_PRODUCTION_SOURCE_MANIFEST}")
        elif [[ -f "$output/rt64.json" && -f "$report/transformations.json" ]]; then
            source_args=(--source-pack "$output" --source-manifest "$report/transformations.json")
        elif [[ "${BTGA_NEURAL:-1}" != 0 &&
                -f "$geometry_private/packs/geometry-ai/rt64.json" &&
                -f "$geometry_private/reviews/geometry-ai/transformations.json" ]]; then
            source_args=(--source-pack "$geometry_private/packs/geometry-ai" \
                         --source-manifest "$geometry_private/reviews/geometry-ai/transformations.json")
        fi
        captures=()
        for capture in "$alpha_private/texture-capture" "$prior_private/texture-captures/"*/ \
                       "$advanced_private/texture-captures/"*/ "$remaster_private/texture-captures/"*/ \
                       "$slice_private/texture-captures/"*/ "$geometry_private/texture-captures/"*/ \
                       "$production_private/texture-captures/"*/; do
            if [[ -d "$capture" ]]; then captures+=(--capture "$capture"); fi
        done
        python3 tools/asset_production.py --rom "$rom_path" --extracted "$private_root/extracted" \
            --models "$private_root/models/vehicle-catalog.json" --output "$production_private" \
            "${captures[@]}" "${source_args[@]}"
        printf 'Shareable aggregate %s/aggregate.json\n' "$production_private"
        ;;
    play-production)
        export BTGA_PRODUCTION_LABEL=MOD-017
        if [[ -f "$production_private/pack/rt64.json" ]]; then
            export BTGA_TEXTURE_PACK="$production_private/pack"
            export BTGA_REMASTER_MANIFEST="$production_private/pack/transformations.json"
        else
            printf 'Run prepare-production to stage the Geometry profile first.\n' >&2
            exit 1
        fi
        exec bash "$repo_root/tools/modernized_local.sh" play-remastered geometry "${2:-original}"
        ;;
    production)
        bash "$repo_root/tools/modernized_local.sh" prepare-production
        bash "$repo_root/tools/modernized_local.sh" build
        exec bash "$repo_root/tools/modernized_local.sh" play-production "${2:-original}"
        ;;
    import-static-artwork)
        source_glb="${2:-$shared_asset_lab/tripo-006-batch-example/industrial-storage-crate/lod1.glb}"
        exec "${blender_command[@]}" --background --factory-startup --python-exit-code 1 \
            --python "$repo_root/tools/import_static_artwork.py" -- "$source_glb" \
            "$production_private/static" --shared "$shared_asset_lab" --extent "${3:-128}" "${@:4}"
        ;;
    prepare-remaster)
        bash "$repo_root/tools/modernized_local.sh" build
        exec bash "$repo_root/tools/modernized_local.sh" remaster-textures "${2:-geometry}" --allow-no-capture
        ;;
    remaster-textures)
        select_profile "${2:-geometry}"
        capture_roots=("$alpha_private/texture-capture")
        for capture in "$prior_private/texture-captures/"*/ "$advanced_private/texture-captures/"*/ \
                       "$remaster_private/texture-captures/"*/ "$slice_private/texture-captures/"*/ "$geometry_private/texture-captures/"*/; do
            if [[ -d "$capture" ]]; then capture_roots+=("$capture"); fi
        done
        if [[ ( "$preset" == slice || "$preset" == geometry ) && "${3:-}" == --allow-no-capture ]]; then
            has_capture=false
            for capture in "${capture_roots[@]}"; do
                if compgen -G "$capture/*.v5.tile.json" >/dev/null; then has_capture=true; break; fi
            done
            if [[ "$has_capture" == false ]]; then
                printf 'Native build ready. Play %s and capture private materials with F8.\n' "$preset"
                exit 0
            fi
        fi
        options=()
        for usage in "$prior_private/texture-usage/"*.json "$advanced_private/texture-usage/"*.json \
                     "$remaster_private/texture-usage/"*.json "$slice_private/texture-usage/"*.json "$geometry_private/texture-usage/"*.json; do
            if [[ -f "$usage" ]]; then options+=(--usage "$usage"); fi
        done
        if [[ "$preset" == geometry ]]; then
            for revision in "$prior_private" "$advanced_private" "$remaster_private" "$slice_private" "$geometry_private"; do
                if [[ -f "$revision/texture-overrides.json" ]]; then
                    options+=(--overrides "$revision/texture-overrides.json")
                fi
            done
        else
            for revision in "$slice_private" "$remaster_private" "$advanced_private" "$prior_private"; do
                if [[ -f "$revision/texture-overrides.json" ]]; then
                    if [[ "$revision" == "$slice_private" && "$preset" != slice ]]; then continue; fi
                    if [[ "$revision" == "$remaster_private" && "$quality" != material-remastered &&
                          "$quality" != ultra && "$quality" != vertical-slice ]]; then
                        continue
                    fi
                    options+=(--overrides "$revision/texture-overrides.json")
                    break
                fi
            done
        fi
        if [[ -n "$neural_directory" ]]; then options+=(--neural-directory "$neural_directory"); fi
        python3 tools/remaster_textures.py build "$output" "${capture_roots[@]}" --profile "$quality" \
            --extracted "$private_root/extracted" --report-dir "$report" "${options[@]}" \
            --detail-strength "${BTGA_DETAIL_STRENGTH:-1}" --neural-strength "${BTGA_NEURAL_STRENGTH:-1}"
        python3 tools/remaster_textures.py validate "$output"
        env -u BTGA_TEXTURE_PACK -u BTGA_REMASTER_MANIFEST bash "$repo_root/tools/modernized_local.sh" remaster-stats "$preset"
        ;;
    set-material)
        exec python3 tools/remaster_textures.py set-material "$geometry_private/texture-overrides.json" "${2:-}" "${3:-}"
        ;;
    remaster-review|remaster-stats)
        select_profile "${2:-geometry}"
        resolve_pack
        if [[ "$preset" == original ]]; then
            printf 'Original profile · stock artwork.\n'
            exit 0
        fi
        if [[ -z "$report" || ! -f "$report/transformations.json" || ! -f "$output/rt64.json" ]]; then
            if [[ "$profile" == override ]]; then
                printf 'Set BTGA_REMASTER_MANIFEST to the override pack’s transformations.json.\n' >&2
            else
                printf 'Prepare the %s pack with remaster-textures %s.\n' "$profile" "$preset" >&2
            fi
            exit 1
        fi
        printf 'Launch profile %s · pack %s\n' "$preset" "$profile"
        python3 tools/texture_review.py "$report/transformations.json" --pack "$output"
        printf 'Private review %s/review.html\n' "$report"
        if [[ "$1" == remaster-review ]]; then
            test -f "$report/review.html"
            exec xdg-open "$report/review.html"
        fi
        ;;
    archive-remaster)
        directory="$archive_root/12-technical-research/MOD-013"
        if [[ -e "$directory" ]]; then
            printf 'Versioned artwork archive already exists: %s\n' "$directory"
            exit 0
        fi
        mkdir -p "$(dirname "$directory")"
        stage="$(mktemp -d "${directory}.XXXXXX")"
        git archive 2a44357206348f79b76ea233de65f1e398951f2d -- COPYING PROJECT_HANDOFF.md docs/MOD-013-ADVANCED-VISUALS.md \
            docs/MODERNIZATION-TOOLKIT.md docs/MOD-002-MODEL-PIPELINE.md port/pc/README.md \
            assets/demo/scout-01.{glb,png,json} assets/demo/scout-v2 assets/modernized \
            tools/create_demo_tank.py tools/create_scout_v2.py tools/create_cinder.py \
            tools/convert_scout_vehicle.py tools/convert_vehicle_artwork.py tools/modern_textures.py \
            tools/remaster_textures.py tools/texture_reconstruction.py tools/n64_texture.py \
            tools/modern_benchmark.py tools/check_repository.py \
            tests/test_remaster_textures.py tests/test_modernized_alpha.py \
            port/pc/recomp/patches/rt64-{modern-presentation,remaster,advanced-visuals}.patch \
            | tar -x -C "$stage"
        mv -T -n "$stage" "$directory"
        printf '%s\n' "$directory"
        ;;
    texture-sheet)
        exec python3 tools/modern_textures.py sheet "$alpha_private/texture-capture" \
            "$alpha_private/texture-sheet.html"
        ;;
    bind-modern-textures)
        shift
        exec python3 tools/modern_textures.py bind "$alpha_private/texture-capture" \
            "$alpha_private/urban-texture-pack" "$@"
        ;;
    generate-cinder)
        "${blender_command[@]}" --background --python-exit-code 1 \
            --python "$repo_root/tools/create_cinder.py" -- \
            --output "${2:-$project_root/independent-art/cinder}"
        ;;
    archive-modern)
        directory="$archive_root/12-technical-research/MOD-011"
        if [[ -e "$directory" ]]; then
            printf 'Versioned modernization archive already exists: %s\n' "$directory"
            exit 0
        fi
        mkdir -p "$(dirname "$directory")"
        stage="$(mktemp -d "${directory}.XXXXXX")"
        mkdir "$stage/tools"
        cp -R assets/modernized "$stage/"
        cp tools/create_cinder.py tools/create_demo_tank.py tools/convert_vehicle_artwork.py \
            tools/convert_scout_vehicle.py tools/modern_textures.py tools/n64_texture.py \
            tools/modern_benchmark.py "$stage/tools/"
        cp assets/profiles/m1a1.json docs/MOD-011-MODERNIZED-ALPHA.md COPYING "$stage/"
        cp port/pc/recomp/patches/rt64-modern-presentation.patch "$stage/"
        mv -T -n "$stage" "$directory"
        printf '%s\n' "$directory"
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
        mkdir -p "$diagnostics_root"
        python3 tools/controller_diagnostic.py --mapping-file "$mapping_path" \
            --output "$diagnostics_root/controllers.json"
        ;;
    validate-demo)
        python3 tools/validate_visual_replacement.py assets/demo/scout-01.json assets/demo/scout-01.glb \
            --output "$diagnostics_root/scout-01-preflight.json"
        ;;
    validate-hull)
        exec ./build-pc-rt64/BattleTanxGA --validate-hull "${2:-assets/demo/scout-wedge.hull}"
        ;;
    convert-scout-hull)
        "${blender_command[@]}" --background --python-exit-code 1 \
            --python "$repo_root/tools/calibrate_hull.py" -- "$repo_root/assets/demo/scout-01.glb" \
            --output "$diagnostics_root/scout-01-calibrated.hull"
        ;;
    generate-artwork)
        "${blender_command[@]}" --background --python-exit-code 1 \
            --python "$repo_root/tools/create_scout_v2.py" -- \
            --output "${2:-$project_root/independent-art/scout-v2}"
        ;;
    convert-artwork)
        source_glb="${2:-$repo_root/assets/demo/scout-v2/scout-01-v2.glb}"
        profile="${3:-enhanced}"
        "${blender_command[@]}" --background --python-exit-code 1 \
            --python "$repo_root/tools/convert_vehicle_artwork.py" -- "$source_glb" \
            --profile "$profile" --calibration "${5:-$repo_root/assets/profiles/m1a1.json}" \
            --output "${4:-$project_root/independent-art/scout-v2-$profile}"
        ;;
    prepare-artwork)
        exec build-pc-rt64/BattleTanxGA --validate-vehicle "$repo_root/assets/modernized/breakwater-native"
        ;;
    import-artwork)
        if [[ -z "${2:-}" ]]; then
            printf 'Usage: import-artwork FILE.glb [ROLES.json] [CACHE_DIRECTORY]\n' >&2
            exit 2
        fi
        import_map=()
        if [[ -n "${3:-}" ]]; then import_map=(--map "$3"); fi
        exec "${blender_command[@]}" --background --python-exit-code 1 \
            --python "$repo_root/tools/import_vehicle_artwork.py" -- "$2" \
            --calibration "$repo_root/assets/profiles/m1a1.json" \
            --output "${4:-$project_root/independent-art/imported}" "${import_map[@]}"
        ;;
    validate-artwork)
        exec ./build-pc-rt64/BattleTanxGA --validate-vehicle "${2:-assets/demo/scout-v2-enhanced}"
        ;;
    preview-artwork)
        exec xdg-open "${2:-$repo_root/assets/demo/scout-v2/scout-01-v2.png}"
        ;;
    play-artwork|capture-artwork|summarize-artwork|bundle-diagnostics)
        profile="${2:-enhanced}"
        selection="${3:-all}"
        case "$profile" in standard|enhanced) ;; *) printf 'Expected standard or enhanced\n' >&2; exit 2 ;; esac
        case "$1" in
            play-artwork) command=play-vehicle ;;
            capture-artwork) command=capture-vehicle ;;
            summarize-artwork) command=analyze-vehicle ;;
            bundle-diagnostics)
                label="M1A1-mod010-v2-$profile-$selection"
                exec python3 tools/bundle_artwork_diagnostics.py "$diagnostics_root" "$label" \
                    "${4:-$diagnostics_root/$label-diagnostics.zip}"
                ;;
        esac
        exec bash "$repo_root/tools/modernized_local.sh" "$command" "v2-$profile" "$selection" "${4:-}"
        ;;
    archive-artwork)
        directory="$archive_root/01-models/MOD-010"
        if [[ -e "$directory" ]]; then
            printf 'Versioned artwork archive already exists: %s\n' "$directory"
            exit 0
        fi
        mkdir -p "$(dirname "$directory")"
        stage="$(mktemp -d "${directory}.XXXXXX")"
        mkdir "$stage/scout-v1" "$stage/tools"
        cp assets/demo/scout-01.{glb,png,json} "$stage/scout-v1/"
        cp -R assets/demo/scout-v2 assets/demo/scout-v2-standard assets/demo/scout-v2-enhanced "$stage/"
        cp assets/profiles/m1a1.json "$stage/"
        cp tools/create_demo_tank.py tools/create_scout_v2.py tools/convert_scout_vehicle.py \
            tools/convert_vehicle_artwork.py tools/bundle_artwork_diagnostics.py "$stage/tools/"
        cp docs/MOD-010-PRODUCTION-ARTWORK.md COPYING "$stage/"
        mv -T -n "$stage" "$directory"
        printf '%s\n' "$directory"
        ;;
    convert-scout-vehicle)
        "${blender_command[@]}" --background --python-exit-code 1 \
            --python "$repo_root/tools/convert_scout_vehicle.py" -- --glb "$repo_root/assets/demo/scout-01.glb" \
            --output "${2:-$project_root/independent-art/scout-vehicle}"
        ;;
    validate-vehicle)
        exec ./build-pc-rt64/BattleTanxGA --validate-vehicle "${2:-assets/demo/scout-vehicle}"
        ;;
    play-vehicle|capture-vehicle|analyze-vehicle)
        artwork="${2:-scout}"
        selection="${3:-all}"
        case "$artwork" in
            scout|diagnostic|v2-standard|v2-enhanced) ;;
            *) printf 'Expected scout, diagnostic, v2-standard or v2-enhanced\n' >&2; exit 2 ;;
        esac
        case "$selection" in
            all|hull|turret|tracks|left_track|right_track) ;;
            *) printf 'Expected all, hull, turret, tracks, left_track or right_track\n' >&2; exit 2 ;;
        esac
        case "$artwork" in
            v2-*) label="M1A1-mod010-$artwork-$selection" ;;
            *) label="M1A1-mod009-$artwork-$selection" ;;
        esac
        if [[ "$1" == analyze-vehicle ]]; then
            options=()
            case "${4:-}" in '') ;; --verbose) options+=(--verbose) ;; *) exit 2 ;; esac
            exec python3 tools/analyze_model_capture.py "${options[@]}" "$diagnostics_root/$label-capture.jsonl" \
                "$private_root/models/M1A1/replacement-diagnostic.json" \
                --submission-log "$diagnostics_root/$label-capture.log" --mode vehicle \
                --output "$diagnostics_root/$label-summary.json"
        fi
        mkdir -p "$diagnostics_root"
        unset BTGA_REPLACEMENT_HULL BTGA_REPLACEMENT_CONTROL BTGA_REPLACEMENT_MATERIAL BTGA_MODEL_CAPTURE_PATH
        case "$artwork" in
            v2-*) package="$repo_root/assets/demo/scout-$artwork" ;;
            *) package="$repo_root/assets/demo/$artwork-vehicle" ;;
        esac
        export BTGA_REPLACEMENT_VEHICLE="${BTGA_ARTWORK_PACKAGE:-$package}"
        export BTGA_REPLACEMENT_COMPONENTS="$selection" BTGA_HULL_COMPARISON=vehicle BTGA_CAPTURE_LABEL="$label"
        export BTGA_QUEUE_CAPTURE=0 BTGA_REPLACEMENT_DIAGNOSTICS=0
        launch=(bash "$repo_root/tools/modernized_local.sh" play)
        log="$diagnostics_root/$label-play.log"
        if [[ "$1" == capture-vehicle ]]; then
            export BTGA_QUEUE_CAPTURE=1 BTGA_REPLACEMENT_DIAGNOSTICS=1
            launch=(bash "$repo_root/tools/modernized_local.sh" capture-model M1A1)
            log="$diagnostics_root/$label-capture.log"
            previous=()
            for result in "$log" "$diagnostics_root/$label-capture.jsonl" "$diagnostics_root/$label-summary.json" "$diagnostics_root/$label-summary.txt"; do
                if [[ -f "$result" ]]; then previous+=("$result"); fi
            done
            if (( ${#previous[@]} )); then
                backup="$(mktemp -d "$diagnostics_root/$label-previous.XXXXXX")"
                mv -- "${previous[@]}" "$backup/"
            fi
        fi
        status=0
        "${launch[@]}" 2>&1 | tee "$log" || status=$?
        printf 'Process exit status %d. Record gameplay and visual results separately. Log: %s\n' \
            "$status" "$log" | tee -a "$log"
        exit "$status"
        ;;
    compare-hull|debug-hull|analyze-hull)
        mode="${2:-}"
        capture="${3:-both}"
        case "$mode" in
            original|descriptor|relocated|inherited|neutral|box) ;;
            *) printf 'Expected one of original, descriptor, relocated, inherited, neutral, box.\n' >&2; exit 2 ;;
        esac
        case "$capture" in
            none|draw|queue|both) ;;
            *) printf 'Expected capture profile none, draw, queue or both.\n' >&2; exit 2 ;;
        esac
        label="M1A1-mod008-$mode-$capture"
        if [[ "$1" == debug-hull ]]; then label="$label-gdb"; fi
        log="$diagnostics_root/$label.log"
        if [[ "$1" == analyze-hull ]]; then
            if [[ "$capture" != draw && "$capture" != both ]]; then
                printf 'This profile has no model capture. Inspect %s for queue records.\n' "$log" >&2
                exit 2
            fi
            exec python3 tools/analyze_model_capture.py "$diagnostics_root/$label-capture.jsonl" \
                "$private_root/models/M1A1/replacement-diagnostic.json" \
                --submission-log "$log" --mode "$mode" --output "$diagnostics_root/$label-summary.json"
        fi
        mkdir -p "$diagnostics_root"
        previous=()
        for result in "$log" "$diagnostics_root/$label-capture.jsonl" "$diagnostics_root/$label-summary.json" "$diagnostics_root/$label-summary.txt"; do
            if [[ -f "$result" ]]; then previous+=("$result"); fi
        done
        if (( ${#previous[@]} )); then
            previous_dir="$(mktemp -d "$diagnostics_root/$label-previous.XXXXXX")"
            mv -- "${previous[@]}" "$previous_dir/"
        fi
        unset BTGA_REPLACEMENT_HULL BTGA_REPLACEMENT_MATERIAL BTGA_REPLACEMENT_CONTROL BTGA_REPLACEMENT_VEHICLE BTGA_REPLACEMENT_COMPONENTS
        unset BTGA_MODEL_CAPTURE_PATH BTGA_REPLACEMENT_DIAGNOSTICS BTGA_QUEUE_CAPTURE BTGA_GDB_LAUNCH
        export BTGA_HULL_COMPARISON="$mode" BTGA_CAPTURE_LABEL="$label"
        case "$capture" in
            queue|both) export BTGA_QUEUE_CAPTURE=1 ;;
        esac
        if [[ "$capture" != none ]]; then export BTGA_REPLACEMENT_DIAGNOSTICS=1; fi
        if [[ "$1" == debug-hull ]]; then export BTGA_GDB_LAUNCH=1; fi
        case "$mode" in
            descriptor|relocated) export BTGA_REPLACEMENT_CONTROL="$mode" ;;
            inherited|neutral) export BTGA_REPLACEMENT_HULL="$repo_root/assets/demo/scout-wedge.hull"
                export BTGA_REPLACEMENT_MATERIAL="$mode" ;;
            box) export BTGA_REPLACEMENT_HULL="$repo_root/assets/demo/diagnostic-box.hull" ;;
        esac
        launch=(bash "$repo_root/tools/modernized_local.sh" play)
        if [[ "$capture" == draw || "$capture" == both ]]; then
            launch=(bash "$repo_root/tools/modernized_local.sh" capture-model M1A1)
        fi
        # An explicit queue value takes precedence over the legacy diagnostics flag.
        export BTGA_QUEUE_CAPTURE="${BTGA_QUEUE_CAPTURE:-0}"
        status=0
        "${launch[@]}" 2>&1 | tee "$log" || status=$?
        printf 'Game exit status %d. Log: %s\n' "$status" "$log" | tee -a "$log"
        exit "$status"
        ;;
    play-replacement|capture-replacement)
        unset BTGA_REPLACEMENT_VEHICLE BTGA_REPLACEMENT_COMPONENTS
        mkdir -p "$diagnostics_root"
        export BTGA_REPLACEMENT_HULL="${2:-$repo_root/assets/demo/scout-wedge.hull}"
        if [[ "$1" == capture-replacement ]]; then
            export BTGA_REPLACEMENT_DIAGNOSTICS=1
            export BTGA_CAPTURE_LABEL=M1A1-replacement
            bash "$repo_root/tools/modernized_local.sh" capture-model M1A1 2>&1 |
                tee "${BTGA_REPLACEMENT_LOG:-$diagnostics_root/M1A1-replacement.log}"
        else
            bash "$repo_root/tools/modernized_local.sh" play 2>&1 |
                tee "${BTGA_REPLACEMENT_LOG:-$diagnostics_root/M1A1-replacement.log}"
        fi
        ;;
    validate-replacement)
        manifest="${2:-assets/demo/scout-01.json}"
        model="${3:-assets/demo/scout-01.glb}"
        mkdir -p "$diagnostics_root"
        python3 tools/validate_visual_replacement.py "$manifest" "$model" \
            --output "$diagnostics_root/replacement-preflight.json"
        ;;
    capture-model)
        model_name="${2:-M1A1}"
        diagnostic="$private_root/models/$model_name/replacement-diagnostic.json"
        test -f "$diagnostic" || { printf 'Missing model diagnostic: %s\n' "$diagnostic" >&2; exit 1; }
        mkdir -p "$diagnostics_root"
        export BTGA_MODEL_CAPTURE_SLOTS
        BTGA_MODEL_CAPTURE_SLOTS="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(",".join(str(x) for x in sorted({r["model_slot"] for r in d["healthy_lod0_references"]})))' "$diagnostic")"
        test -n "$BTGA_MODEL_CAPTURE_SLOTS" || { printf 'Model diagnostic contains no slots\n' >&2; exit 1; }
        export BTGA_MODEL_CAPTURE_PATH="$diagnostics_root/${BTGA_CAPTURE_LABEL:-$model_name}-capture.jsonl"
        export BTGA_MODEL_CAPTURE_MAX_RECORDS="${BTGA_MODEL_CAPTURE_MAX_RECORDS:-128}"
        export BTGA_MODEL_CAPTURE_FRAMES="${BTGA_MODEL_CAPTURE_FRAMES:-1200}"
        exec bash "$repo_root/tools/modernized_local.sh" play
        ;;
    analyze-model|analyze-replacement)
        model_name="${2:-M1A1}"
        capture_label="$model_name"
        if [[ "$1" == analyze-replacement ]]; then
            model_name=M1A1
            capture_label=M1A1-replacement
        fi
        python3 tools/analyze_model_capture.py "$diagnostics_root/$capture_label-capture.jsonl" \
            "$private_root/models/$model_name/replacement-diagnostic.json" \
            --output "$diagnostics_root/$capture_label-capture-summary.json"
        ;;
    blender)
        model_name="${2:-M1A1}"
        output="$private_root/models/$model_name"
        "${blender_command[@]}" --background --python "$repo_root/tools/blender_inspect_tank.py" -- \
            --input "$output/$model_name.obj" --output "$output/$model_name-inspection.blend" \
            --glb "$output/$model_name-original-reference.glb" \
            --preview "$output/$model_name-solid.png" \
            --textured-preview "$output/$model_name-textured.png"
        ;;
    demo)
        "${blender_command[@]}" --background --python "$repo_root/tools/create_demo_tank.py" -- \
            --output "$project_root/independent-art/scout-01"
        ;;
    build|build-debug)
        if [[ -d "${RT64_ROOT:-$repo_root/.deps/rt64}" ]]; then
            bash port/pc/recomp/bootstrap_rt64.sh --patch-only
        fi
        if [[ ! -f port/pc/recomp/generated/btga.toml.sha256 ]] || \
           [[ "$(sha256sum port/pc/recomp/btga.toml | cut -d' ' -f1)" != "$(cat port/pc/recomp/generated/btga.toml.sha256)" ]]; then
            BTGA_ROM="$rom_path" bash port/pc/recomp/prepare.sh
        fi
        build_type=Release
        if [[ "$1" == build-debug ]]; then build_type=RelWithDebInfo; fi
        if [[ ! -f build-pc-rt64/CMakeCache.txt || "$1" == build-debug ]]; then
            cmake -S port/pc -B build-pc-rt64 -G Ninja -DCMAKE_BUILD_TYPE="$build_type" \
                -DBTGA_BUILD_RECOMP=ON -DBTGA_BUILD_RUNTIME_PROBE=ON -DBTGA_BUILD_RT64=ON \
                -DBTGA_RT64_ROOT="${RT64_ROOT:-$repo_root/.deps/rt64}"
        fi
        cmake --build build-pc-rt64 --target btga_runtime_probe --parallel 4
        ;;
    play)
        test -f "$rom_path" || { printf 'Missing local ROM: %s\n' "$rom_path" >&2; exit 1; }
        if [[ -f "$mapping_path" ]]; then
            export SDL_GAMECONTROLLERCONFIG_FILE="${SDL_GAMECONTROLLERCONFIG_FILE:-$mapping_path}"
        elif [[ -z "${SDL_GAMECONTROLLERCONFIG_FILE:-}" && "${BTGA_ALLOW_BUILTIN_MAPPING:-0}" != 1 ]]; then
            printf 'Missing SDL2 mapping file: %s\n' "$mapping_path" >&2
            exit 1
        fi
        if [[ "${BTGA_GDB_LAUNCH:-0}" == 1 ]]; then
            command -v gdb >/dev/null || { printf 'Install gdb in battletanx-build first.\n' >&2; exit 1; }
            exec gdb -nx -batch --return-child-result \
                -iex 'set auto-load off' -iex 'set debuginfod enabled off' \
                -ex 'set print thread-events off' -ex 'set print elements 16' \
                -ex 'set pagination off' -ex 'set disable-randomization off' -ex run \
                -ex 'python exec("if gdb.selected_inferior().threads():\n for cmd in (\"info threads\", \"thread apply all bt 24\", \"info symbol $pc\", \"info line *$pc\"):\n  gdb.execute(cmd)")' \
                --args ./build-pc-rt64/BattleTanxGA --play "$rom_path"
        fi
        if command -v mangohud >/dev/null 2>&1; then
            exec mangohud ./build-pc-rt64/BattleTanxGA --play "$rom_path"
        fi
        exec ./build-pc-rt64/BattleTanxGA --play "$rom_path"
        ;;
    archive)
        mkdir -p "$archive_root/01-models" "$archive_root/04-gameplay-mechanics" \
            "$archive_root/12-technical-research" "$archive_root/13-handoff-documents"
        cp -Ru assets/demo/scout-vehicle assets/demo/diagnostic-vehicle "$archive_root/01-models/"
        cp -u assets/demo/scout-01.glb assets/demo/scout-01.png assets/demo/scout-01.json assets/demo/scout-wedge.hull assets/demo/diagnostic-box.hull "$archive_root/01-models/"
        cp -u docs/MOD-002-MODEL-PIPELINE.md docs/MOD-003-MODERNIZATION.md \
            docs/MOD-004-NATIVE-MODEL.md docs/MOD-005-GEOMETRY-ADAPTER.md \
            docs/MOD-006-REPLACEMENT-STABILIZATION.md docs/MOD-007-RUNTIME-GEOMETRY.md \
            docs/MOD-008-NATIVE-RENDER-STABILITY.md docs/MOD-009-COMPLETE-VEHICLE.md "$archive_root/12-technical-research/"
        cp -u tools/create_demo_tank.py tools/validate_visual_replacement.py \
            tools/preview_quality.py tools/calibrate_hull.py tools/convert_scout_vehicle.py "$archive_root/12-technical-research/"
        cp -u docs/MOD-003-BROWSERTANX-REFERENCE.md "$archive_root/04-gameplay-mechanics/"
        cp -u docs/MOD-001-CLOSEOUT.md "$archive_root/13-handoff-documents/"
        ;;
    *)
        printf 'MOD-016 commands: prepare-remaster [PROFILE], remaster-textures [PROFILE], play-remastered [PRESET], remaster-review [PROFILE], remaster-stats [PROFILE], archive-remaster\n' >&2
        printf 'MOD-011 commands: play-modern [modern|performance|original], texture-sheet, bind-modern-textures MATERIAL=HASH..., generate-cinder [DIR], archive-modern\n' >&2
        printf 'Usage: %s {sync|production [ART]|prepare-production|play-production [ART]|import-static-artwork [FILE.glb] [EXTENT] [OPTIONS]|prepare-remaster [PROFILE]|play-remastered [PROFILE] [ART]|remaster-textures [PROFILE]|remaster-stats [PROFILE]|remaster-review [PROFILE]|set-material HASH MATERIAL|prepare-artwork|import-artwork FILE.glb [ROLES.json] [CACHE_DIRECTORY]|extract|export [NAME]|batch|blender [NAME]|demo|controller|validate-demo|validate-replacement|validate-hull [PATH]|validate-vehicle [DIR]|convert-scout-vehicle [DIR]|play-vehicle [ART] [PART]|capture-vehicle [ART] [PART]|analyze-vehicle [ART] [PART]|compare-hull MODE [PROFILE]|debug-hull MODE [PROFILE]|analyze-hull MODE [PROFILE]|convert-scout-hull|play-replacement [PATH]|capture-replacement [PATH]|analyze-replacement|capture-model [NAME]|analyze-model [NAME]|build|build-debug|play|archive|generate-artwork|convert-artwork|validate-artwork|preview-artwork|play-artwork|capture-artwork|summarize-artwork|bundle-diagnostics|archive-artwork}\n' "$0" >&2
        exit 2
        ;;
esac
