"""让 `python -m unittest discover -s tests -t .` 无需安装即可 import chessmate 包。

pytest 用户由仓库根目录的 conftest.py 处理；两处做同一件事，保证两种运行方式一致。
"""

import sys
from pathlib import Path

_SRC = str(Path(__file__).resolve().parent.parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
