#!/usr/bin/env python3
"""Inspect SDL2 controller recognition on the current host without a ROM."""

import argparse
import ctypes
import ctypes.util
import json
import os
from pathlib import Path


def inspect(mapping_file: Path | None) -> dict:
    library = ctypes.util.find_library("SDL2")
    if library is None:
        raise RuntimeError("SDL2 library is unavailable in this environment")
    sdl = ctypes.CDLL(library)
    sdl.SDL_Init.argtypes = [ctypes.c_uint32]
    sdl.SDL_Init.restype = ctypes.c_int
    sdl.SDL_GetError.restype = ctypes.c_char_p
    sdl.SDL_GameControllerAddMappingsFromFile.argtypes = [ctypes.c_char_p]
    sdl.SDL_GameControllerAddMappingsFromFile.restype = ctypes.c_int
    sdl.SDL_NumJoysticks.restype = ctypes.c_int
    sdl.SDL_JoystickNameForIndex.argtypes = [ctypes.c_int]
    sdl.SDL_JoystickNameForIndex.restype = ctypes.c_char_p
    sdl.SDL_IsGameController.argtypes = [ctypes.c_int]
    sdl.SDL_IsGameController.restype = ctypes.c_int
    sdl.SDL_GameControllerNameForIndex.argtypes = [ctypes.c_int]
    sdl.SDL_GameControllerNameForIndex.restype = ctypes.c_char_p
    report = {"mapping_file": str(mapping_file) if mapping_file else None,
              "mapping_lines_loaded": None, "devices": [], "recognized_count": 0}
    if mapping_file and not mapping_file.is_file():
        report["error"] = f"Mapping file is missing: {mapping_file}"
        return report
    if sdl.SDL_Init(0x00002000) != 0:
        raise RuntimeError(sdl.SDL_GetError().decode(errors="replace"))
    try:
        if mapping_file:
            loaded = sdl.SDL_GameControllerAddMappingsFromFile(os.fsencode(mapping_file))
            if loaded < 0:
                report["error"] = sdl.SDL_GetError().decode(errors="replace")
            else:
                report["mapping_lines_loaded"] = loaded
        for index in range(max(sdl.SDL_NumJoysticks(), 0)):
            recognized = bool(sdl.SDL_IsGameController(index))
            raw_name = sdl.SDL_JoystickNameForIndex(index)
            mapped_name = sdl.SDL_GameControllerNameForIndex(index) if recognized else None
            report["devices"].append({
                "index": index,
                "joystick_name": raw_name.decode(errors="replace") if raw_name else None,
                "recognized_gamecontroller": recognized,
                "controller_name": mapped_name.decode(errors="replace") if mapped_name else None,
            })
            report["recognized_count"] += int(recognized)
    finally:
        sdl.SDL_Quit()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mapping-file", type=Path,
                        default=Path(os.environ["SDL_GAMECONTROLLERCONFIG_FILE"])
                        if os.environ.get("SDL_GAMECONTROLLERCONFIG_FILE") else None)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = inspect(args.mapping_file)
    except (OSError, RuntimeError) as error:
        report = {"error": str(error), "devices": [], "recognized_count": 0}
    payload = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload)
    print(payload, end="")
    if report.get("error"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
