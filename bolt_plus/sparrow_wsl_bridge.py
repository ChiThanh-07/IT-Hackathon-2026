"""Transparent Windows -> WSL2 native /tmp bridge for sparrow_i1.

Allows hybrid_v1/frozen/solver/parity_i1/parity_i1.py to run unmodified on Windows Python
while executing the static-pie Linux sparrow_i1 binary at full native speed inside WSL2 /tmp.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

SPARROW_EXE = Path(
    r"C:\Users\ADMIN\.gemini\antigravity\brain\86169739-1b23-4e83-9cf1-187d28e03912"
    r"\scratch\lnk_repo\experiments\hybrid_v1\frozen\solver\parity_i1\bin\sparrow_i1"
)


def win_to_wsl(p: Path) -> str:
    s = str(p.resolve()).replace("\\", "/")
    if len(s) >= 2 and s[1] == ":":
        return f"/mnt/{s[0].lower()}{s[2:]}"
    return s


def main() -> int:
    args = sys.argv[1:]
    cwd = Path.cwd()
    wsl_exe = win_to_wsl(SPARROW_EXE)

    # Fast path for --help / --version self-check
    if any(a in ("-h", "--help", "-V", "--version") for a in args):
        p = subprocess.run(["wsl", "-d", "Ubuntu", "--", wsl_exe, *args])
        return p.returncode

    tmp_linux = f"/tmp/spb_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    wsl_cwd = win_to_wsl(cwd)

    # Forward SPARROW_* env vars
    env_parts = []
    for k, v in os.environ.items():
        if k.startswith("SPARROW_") and not k.endswith("_EXE"):
            env_parts.append(f"{k}='{v}'")
    env_str = (" ".join(env_parts) + " ") if env_parts else ""

    # Translate any file path arguments (-i, --tune-file) and copy them into tmp_linux
    copy_cmds = []
    new_args = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-i", "--input", "--tune-file") and i + 1 < len(args):
            fp = Path(args[i + 1])
            if not fp.is_absolute():
                fp = cwd / fp
            dst_name = f"arg_{i}_{fp.name}"
            copy_cmds.append(f"cp '{win_to_wsl(fp)}' '{tmp_linux}/{dst_name}'")
            new_args.extend([a, dst_name])
            i += 2
        else:
            new_args.append(a)
            i += 1

    arg_str = " ".join(f"'{x}'" for x in new_args)
    copies = " && ".join(copy_cmds) if copy_cmds else "true"
    bash_cmd = (
        f"mkdir -p {tmp_linux} && {copies} && cd {tmp_linux} && "
        f"{env_str}'{wsl_exe}' {arg_str}; RC=$?; "
        f"mkdir -p '{wsl_cwd}/output'; "
        f"if [ -f {tmp_linux}/output/final_kit.json ]; then cp {tmp_linux}/output/final_kit.json '{wsl_cwd}/output/final_kit.json'; fi; "
        f"rm -rf {tmp_linux}; exit $RC"
    )
    p = subprocess.run(["wsl", "-d", "Ubuntu", "--", "bash", "-c", bash_cmd])
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())
