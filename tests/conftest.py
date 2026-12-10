import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def pytest_configure(config):
    # Keep pytest temp folders inside the project (D:\sentinel\.pytest_tmp), never in the user's C: temp folder
    # (that folder was not writable on the laptop: WinError 5 on C:\Users\...\Temp\pytest-of-<user>, 10 Dec 19:39).
    if not config.option.basetemp:
        config.option.basetemp = str(ROOT / ".pytest_tmp")
