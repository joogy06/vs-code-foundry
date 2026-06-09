#!/usr/bin/env python3
"""install-personal-os — shim that delegates to install-foundry.py.

After the 2026-05-18 merge that folded vs-code-personal-os in as the
personal-os/ subsystem, the canonical installer is install-foundry.py
with --with-personal-os (default ON). This shim exists for users with
muscle memory who type `install-personal-os` and for the personal-os-only
smoke-test path. See docs/plans/2026-05-18-personal-os-merge-design.md §7.2.
"""
import os
import subprocess
import sys

if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    target = os.path.join(here, "install-foundry.py")
    sys.exit(subprocess.run(
        [sys.executable, target, "--with-personal-os", *sys.argv[1:]]
    ).returncode)
