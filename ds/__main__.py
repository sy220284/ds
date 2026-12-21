"""Allow the CLI to run as python -m ds."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
