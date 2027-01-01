"""Export synthetic demo releases using your locally installed official Godot templates."""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--godot", default="godot", help="Path to Godot 4.8 executable")
    parser.add_argument("--include-regression-fixture", action="store_true", help="Also export an intentionally broken synthetic v2 for negative-control tests")
    parser.add_argument("--include-native-fixtures", action="store_true", help="Also export the native FileAccess / IndexedDB demo")
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    files = ("project.godot", "export_presets.cfg", "Main.tscn", "Main.gd", "Version.gd", "Inspect.gd")
    variants = [("v1", 1, True, False, False), ("v2", 2, True, False, False)]
    if args.include_regression_fixture:
        variants.append(("v2-broken", 2, False, False, False))
        variants.append(("v2-reset-corrupt", 2, True, False, True))
    if args.include_native_fixtures:
        variants.extend([("native-v1", 1, True, True, False), ("native-v2", 2, True, True, False)])
        if args.include_regression_fixture:
            variants.append(("native-v2-broken", 2, False, True, False))
            variants.append(("native-v2-reset-corrupt", 2, True, True, True))
    for name, version, migrate, native, reset_corrupt in variants:
        destination = base / "build" / name
        if destination.exists():
            raise SystemExit(f"Build directory already exists: {destination}. Back it up or choose a clean checkout before rebuilding.")
        with tempfile.TemporaryDirectory(prefix="release-guard-demo-") as tmp:
            game = Path(tmp) / "game"
            game.mkdir()
            for source in files:
                shutil.copyfile(base / "game" / source, game / source)
            (game / "Version.gd").write_text(f"extends RefCounted\nconst NUMBER = {version}\nconst MIGRATE = {str(migrate).lower()}\nconst NATIVE = {str(native).lower()}\nconst RESET_CORRUPT_FOR_TEST = {str(reset_corrupt).lower()}\n", encoding="utf-8")
            subprocess.run([args.godot, "--headless", "--path", str(game), "--import"], check=True, timeout=180)
            out = Path(tmp) / "web"
            out.mkdir()
            subprocess.run([args.godot, "--headless", "--path", str(game), "--export-release", "Web", str(out/"index.html")], check=True, timeout=180)
            if not (out/"index.html").is_file() or not (out/"index.wasm").is_file() or not (out/"index.pck").is_file():
                raise SystemExit("Missing Web build files. Install matching Godot Web export templates.")
            shutil.copytree(out, destination)
            print(f"Built {destination}")
if __name__ == "__main__":
    main()
