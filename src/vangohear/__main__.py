"""Main entry point for vangohear CLI."""

import sys
from .cli.commands import main

if __name__ == "__main__":
    sys.exit(main())