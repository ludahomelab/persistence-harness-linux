"""The tests of tests/ that apply to the Linux version, run where it lives: on Debian 13, with its own Python.

Left out are those for parts that this version does not have (docs/FROM-WINDOWS.md): the Windows installer's crash
detection of QEMU, the choice and the start of local engines, Windows' folder dialog, and night mode."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
APPLY = (
    "test_linux_parts",
    "test_linux_cloud",
    "test_from_source_window",
    "test_linux_relay",
    "test_linux_update",
    "test_from_the_original",
    "test_linux_pair",
    "test_open_archive",
    "test_pair_and_link",
    "test_after_a_restart",
    "test_other_account",
    "test_peer_link",
    "test_peer_off",
    "test_peer_owner",
    "test_peer_page",
    "test_peer_relay",
    "test_peer_runs",
    "test_peer_training",
    "test_relay_wall",
    "test_server_address",
    "test_shared_faults",
    "test_strata_server",
    "test_training_data",
    "test_training_lessons",
    "test_web_filter",
)

if __name__ == "__main__":
    sys.path[:1] = [str(HERE.parent), str(HERE)]  # (instead of this folder, whose vm.py is not the package vm)
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in APPLY)
    sys.exit(not unittest.TextTestRunner(verbosity=1, warnings="ignore").run(suite).wasSuccessful())
