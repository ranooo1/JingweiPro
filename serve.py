#!/usr/bin/env python3
"""Start Zitie from wherever this file lies:  python3 serve.py --port 8889"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from zitie.app import main  # noqa: E402

if __name__ == "__main__":
    main()
