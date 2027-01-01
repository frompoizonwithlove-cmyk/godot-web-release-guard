"""Export two QA releases and a production-like release of the consumer fixture."""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", default="godot")
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    for name, version, qa in (("v1", 1, True), ("v2", 2, True), ("production", 2, False)):
        destination = base / "build" / name
        if destination.exists():
            raise SystemExit(f"Build already exists: {destination}. Choose a clean checkout.")
        with tempfile.TemporaryDirectory(prefix="release-guard-consumer-") as directory:
            game = Path(directory) / "game"
            game.mkdir()
            for source in ("project.godot","export_presets.cfg","Main.tscn","Main.gd","Version.gd","ReleaseGuardAdapter.gd"):
                shutil.copyfile(base/"game"/source, game/source)
            (game / "Version.gd").write_text(f"extends RefCounted\nconst NUMBER = {version}\n", encoding="utf-8")
            if not qa:
                preset = game / "export_presets.cfg"
                preset.write_text(preset.read_text().replace('custom_features="release_guard_qa"', 'custom_features=""'), encoding="utf-8")
            out = Path(directory) / "web"
            out.mkdir()
            subprocess.run([args.godot, "--headless", "--path", str(game), "--import"], check=True, timeout=180)
            subprocess.run([args.godot, "--headless", "--path", str(game), "--export-release", "Web", str(out/"index.html")], check=True, timeout=180)
            if not all((out / f).is_file() for f in ("index.html","index.wasm","index.pck")):
                raise RuntimeError("Missing Web build files; install matching Godot templates")
            shutil.copytree(out, destination)
            print("Built", destination)


if __name__ == "__main__":
    main()
