"""让 pytest 无需安装本项目即可 import src/ 下的 chessmate 包。

用 unittest 运行时由 tests/__init__.py 做同一件事，两处保持一致，
这样 `pytest` 与 `python -m unittest discover` 两种入口行为相同。
"""

import sys
from pathlib import Path

_SRC = str(Path(__file__).resolve().parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
