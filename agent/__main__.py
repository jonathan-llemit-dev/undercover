"""Work the claims queue from the command line."""

import sys

from agent.main import cli

if __name__ == "__main__":
    raise SystemExit(cli(sys.argv[1:]))
