import os
import shutil
import subprocess


def __lldb_init_module(debugger, internal_dict):
    candidates = [
        shutil.which("rustc"),
        os.path.expanduser("~/.cargo/bin/rustc"),
        os.path.expanduser("~/.local/share/mise/shims/rustc"),
    ]
    rustc = next((p for p in candidates if p and os.path.isfile(p)), None)
    if not rustc:
        return
    try:
        sysroot = subprocess.check_output(
            [rustc, "--print", "sysroot"], text=True
        ).strip()
        lookup = os.path.join(sysroot, "lib", "rustlib", "etc", "lldb_lookup.py")
        if os.path.isfile(lookup):
            debugger.HandleCommand(f'command script import "{lookup}"')
    except Exception:
        pass
