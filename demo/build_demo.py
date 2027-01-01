"""Export two synthetic demo releases using your locally installed official Godot templates."""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", default="godot", help="Path to Godot 4.8 executable")
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    files = ("project.godot", "export_presets.cfg", "Main.tscn", "Main.gd", "Version.gd", "Inspect.gd")
    for version in (1, 2):
        destination = base / "build" / f"v{version}"
        if destination.exists():
            raise SystemExit(f"Build directory already exists: {destination}. Back it up or choose a clean checkout before rebuilding.")
        with tempfile.TemporaryDirectory(prefix="release-guard-demo-") as tmp:
            game = Path(tmp)
            for name in files:
                shutil.copyfile(base / "game" / name, game / name)
            (game / "Version.gd").write_text(f"extends RefCounted\nconst NUMBER = {version}\n", encoding="utf-8")
            subprocess.run([args.godot, "--headless", "--path", str(game), "--import"], check=True)
            out = game / "web"
            out.mkdir()
            subprocess.run([args.godot, "--headless", "--path", str(game), "--export-release", "Web", str(out/"index.html")], check=True)
            if not (out/"index.html").is_file() or not (out/"index.wasm").is_file() or not (out/"index.pck").is_file():
                raise SystemExit("Missing Web build files. Install matching Godot Web export templates.")
            shutil.copytree(out, destination)
            print(f"Built {destination}")
if __name__ == "__main__":
    main()
