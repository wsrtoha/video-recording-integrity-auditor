"""Entry point: python -B -m recording_audit audit < archive.json"""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
