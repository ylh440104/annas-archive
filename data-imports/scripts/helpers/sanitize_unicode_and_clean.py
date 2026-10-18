#!/bin/python3

import sys

# Run with PYTHONIOENCODING=UTF8:ignore

for line in sys.stdin:
    if 'NOTE_VERBOSITY' not in line:
        print(line)
