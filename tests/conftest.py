"""Suite-wide test setup.

rgbmatrix is a Pi-only C++ extension that does not exist on Mac, so any
module importing matrix_backend must resolve to RGBMatrixEmulator. This
env var has to be set before pytest imports the test modules, which is
why it lives here rather than in an individual test file.
"""
import os
import sys

import pytest

os.environ.setdefault("METRO_DISPLAY_EMULATOR", "1")


@pytest.fixture(autouse=True)
def _restore_matrix_backend():
    """test_matrix_backend.py deliberately reloads the backend against fake
    modules and pops it from sys.modules. Snapshot and restore it so a
    later test that imports it lazily gets the real emulator-backed module
    rather than the leftover fakes."""
    saved = sys.modules.get("metro_display.matrix_backend")
    yield
    if saved is not None:
        sys.modules["metro_display.matrix_backend"] = saved
    else:
        sys.modules.pop("metro_display.matrix_backend", None)
