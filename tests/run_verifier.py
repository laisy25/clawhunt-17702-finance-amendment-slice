#!/usr/bin/env python3
"""Run the protected public suite and the hidden amendment suite."""

from __future__ import annotations

import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, "/app")
os.chdir("/app")

interfaces = sorted(os.listdir("/sys/class/net"))
print("NET_INTERFACES", interfaces)
if interfaces != ["lo"]:
    print("network isolation check failed")
    raise SystemExit(2)

loader = unittest.TestLoader()
suite = unittest.TestSuite()
suite.addTests(loader.discover("/tests/public", pattern="test_public.py"))
suite.addTests(loader.discover("/tests/hidden", pattern="test_amendments.py"))

result = unittest.TextTestRunner(verbosity=2).run(suite)
print(
    "VERIFIER_RESULT "
    f"tests={result.testsRun} failures={len(result.failures)} "
    f"errors={len(result.errors)} skipped={len(result.skipped)}"
)
expected = 18
if result.testsRun < expected or result.skipped:
    raise SystemExit(1)
raise SystemExit(0 if result.wasSuccessful() else 1)
