import importlib.util
from pathlib import Path


def _load_dev_reload():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "dev_reload.py"
    spec = importlib.util.spec_from_file_location("dev_reload", script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_collect_watch_files_includes_app_fonts_and_config(tmp_path):
    dev_reload = _load_dev_reload()

    (tmp_path / "src" / "metro_display").mkdir(parents=True)
    (tmp_path / "fonts").mkdir()
    py_file = tmp_path / "src" / "metro_display" / "app.py"
    font_file = tmp_path / "fonts" / "5x8.bdf"
    env_file = tmp_path / ".env"
    config_file = tmp_path / "emulator_config.json"
    ignored_file = tmp_path / "src" / "metro_display" / "app.pyc"

    for path in (py_file, font_file, env_file, config_file, ignored_file):
        path.write_text("", encoding="utf-8")

    watched = set(dev_reload.collect_watch_files(tmp_path))

    assert py_file in watched
    assert font_file in watched
    assert env_file in watched
    assert config_file in watched
    assert ignored_file not in watched
