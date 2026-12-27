"""Desktop entry point for both a source checkout and the Windows executable."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    from chessmate_gui.app import main
    main(self_test=sys.argv[1:] == ["--self-test"])
