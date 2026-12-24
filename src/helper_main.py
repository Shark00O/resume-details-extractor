"""Development entry point for the helper processes. The installed program uses app_main.py for every role."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(root / "src"), str(root / ".venv" / "Lib" / "site-packages")]

from resume_extractor.helpers import main  # noqa: E402

if __name__ == "__main__":
    main(sys.argv[1:])
