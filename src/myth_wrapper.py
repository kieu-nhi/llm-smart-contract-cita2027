#!/usr/bin/env python3
"""Run Mythril CLI with the integer overflow module (SWC-101) forced ON.

Why: Mythril 0.24.8 turns IntegerArithmetics off when it does not know the solc version
(it assumes solc >= 0.8, which checks overflow itself). We give solc through PATH /
solc-select instead of --solv (--solv needs internet), so Mythril would silently skip
SWC-101. All Set A contracts use solc 0.4.x/0.5.x, so the module must run.
Set B (solc >= 0.8) should NOT use this wrapper.
Usage: python myth_wrapper.py analyze <file> [mythril options]
"""
import sys
from mythril.mythril.mythril_disassembler import MythrilDisassembler

MythrilDisassembler.check_run_integer_module = lambda self, source_file: True

from mythril.interfaces.cli import main

sys.argv[0] = "myth"
sys.exit(main())
