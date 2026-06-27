import importlib
import sys
import types


def _reload_backend(monkeypatch, use_emulator):
    rgbmatrix = types.ModuleType("rgbmatrix")
    rgbmatrix.RGBMatrix = object()
    rgbmatrix.RGBMatrixOptions = object()
    rgbmatrix.graphics = object()

    emulator = types.ModuleType("RGBMatrixEmulator")
    emulator.RGBMatrix = object()
    emulator.RGBMatrixOptions = object()
    emulator.graphics = object()

    monkeypatch.setitem(sys.modules, "rgbmatrix", rgbmatrix)
    monkeypatch.setitem(sys.modules, "RGBMatrixEmulator", emulator)
    sys.modules.pop("metro_display.matrix_backend", None)

    if use_emulator:
        monkeypatch.setenv("METRO_DISPLAY_EMULATOR", "1")
    else:
        monkeypatch.delenv("METRO_DISPLAY_EMULATOR", raising=False)

    return importlib.import_module("metro_display.matrix_backend")


def test_matrix_backend_uses_rgbmatrix_by_default(monkeypatch):
    backend = _reload_backend(monkeypatch, use_emulator=False)

    assert backend.BACKEND_NAME == "rgbmatrix"
    assert backend.RGBMatrix is sys.modules["rgbmatrix"].RGBMatrix
    assert backend.graphics is sys.modules["rgbmatrix"].graphics


def test_matrix_backend_uses_emulator_when_enabled(monkeypatch):
    backend = _reload_backend(monkeypatch, use_emulator=True)

    assert backend.BACKEND_NAME == "RGBMatrixEmulator"
    assert backend.RGBMatrix is sys.modules["RGBMatrixEmulator"].RGBMatrix
    assert backend.graphics is sys.modules["RGBMatrixEmulator"].graphics
