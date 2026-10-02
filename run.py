"""Compatibility entry point for source checkouts and Windows launchers."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
from pti.entrypoint import main as console_main


def main() -> int:
    return console_main(Path(__file__).parent)


if __name__ == "__main__":
    raise SystemExit(main())
