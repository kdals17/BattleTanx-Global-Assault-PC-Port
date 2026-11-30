#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/../../.." && pwd)"
destination="${RT64_ROOT:-$root/.deps/rt64}"
revision="23cab603c4f9f4a8b369b38e036f1aa484603878"

case "${1:-}" in
    "")
        if [[ ! -d "$destination/.git" ]]; then
            git clone https://github.com/rt64/rt64.git "$destination"
        fi
        git -C "$destination" fetch --depth=1 origin "$revision"
        git -C "$destination" checkout --detach "$revision"
        git -C "$destination" submodule update --init --recursive --depth=1
        ;;
    --patch-only) ;;
    *) echo "Usage: $0 [--patch-only]" >&2; exit 2 ;;
esac

actual="$(git -C "$destination" rev-parse HEAD)"
[[ "$actual" == "$revision" ]] || {
    echo "RT64 revision mismatch: expected $revision, got $actual" >&2
    exit 1
}

nfd="$destination/src/contrib/nativefiledialog-extended"
patch="$root/port/pc/recomp/patches/rt64-nfd-stub.patch"
if git -C "$nfd" apply --check "$patch" 2>/dev/null; then
    git -C "$nfd" apply "$patch"
elif ! git -C "$nfd" apply --reverse --check "$patch" 2>/dev/null; then
    echo "RT64 file-dialog patch does not apply cleanly" >&2
    exit 1
fi

for name in custom-overlay modern-presentation remaster advanced-visuals material-remaster vertical-slice geometry-modernization; do
    patch="$root/port/pc/recomp/patches/rt64-$name.patch"
    # The remaster patch extends several hunks of the earlier presentation patch.
    if [[ "$name" == modern-presentation ]] &&
        git -C "$destination" apply --reverse --check "$root/port/pc/recomp/patches/rt64-remaster.patch" 2>/dev/null; then
        continue
    fi
    if [[ "$name" == advanced-visuals ]] &&
        git -C "$destination" apply --reverse --check "$root/port/pc/recomp/patches/rt64-material-remaster.patch" 2>/dev/null; then
        continue
    fi
    if git -C "$destination" apply --check "$patch" 2>/dev/null; then
        git -C "$destination" apply "$patch"
    elif ! git -C "$destination" apply --reverse --check "$patch" 2>/dev/null; then
        echo "RT64 $name patch does not apply cleanly" >&2
        exit 1
    fi
done

echo "RT64 ready at $destination ($actual)"
