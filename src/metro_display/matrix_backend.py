import os


if os.environ.get("METRO_DISPLAY_EMULATOR") == "1":
    from RGBMatrixEmulator import RGBMatrix, RGBMatrixOptions, graphics

    BACKEND_NAME = "RGBMatrixEmulator"
else:
    from rgbmatrix import RGBMatrix, RGBMatrixOptions, graphics

    BACKEND_NAME = "rgbmatrix"
