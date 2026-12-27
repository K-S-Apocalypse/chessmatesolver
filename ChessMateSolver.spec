"""Build a single offline Windows executable with PyInstaller."""
from pathlib import Path

root = Path(SPECPATH)
icon = root / "src" / "chessmate_gui" / "knight.ico"
analysis = Analysis(
    [str(root / "gui.py")],
    pathex=[str(root / "src")],
    datas=[
        (str(root / "examples" / "puzzles.csv"), "examples"),
        (str(icon), "chessmate_gui"),
    ],
    excludes=["chess", "pytest", "unittest"],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="ChessMateSolver",
    console=False,
    icon=str(icon),
    upx=False,
)
