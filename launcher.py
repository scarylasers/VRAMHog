"""Entry point for the frozen (PyInstaller) build.

The build cannot target `vramhog/main.py` directly: PyInstaller executes the
entry script as `__main__`, so it has no parent package and every
`from . import ...` inside it raises

    ImportError: attempted relative import with no known parent package

Importing the package from a shim keeps `vramhog.main` a normal submodule.
Running from source is unaffected -- use `python -m vramhog.main` for that.
"""

import sys

from vramhog.main import main

if __name__ == "__main__":
    sys.exit(main())
