# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Upgrade the pylint that the primer uses to the last commit of pylint's main.

The primer lints open source projects with a pinned pylint, so that a change in
pylint never shows up as the effect of an astroid pull request.

tbump runs this script with the new version, and the pin only moves for a major
or minor release. Run it without a version to upgrade the pin at another time.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from subprocess import check_output

PYLINT_URL = "https://github.com/pylint-dev/pylint"
PYLINT_SHA_PATH = Path(".github/primer_pylint_sha.txt")
MAJOR_OR_MINOR_RELEASE = re.compile(r"\d+\.\d+\.0")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "version",
        nargs="?",
        help="The new version of astroid. Without it, the pin is always upgraded.",
    )
    args = parser.parse_args()

    if args.version and not MAJOR_OR_MINOR_RELEASE.fullmatch(args.version):
        print(f"{args.version} is not a major or minor release: pylint stays the same.")
        return

    output = check_output(
        ["git", "ls-remote", PYLINT_URL, "refs/heads/main"], text=True
    )
    if not (match := re.match(r"[0-9a-f]{40}\b", output)):
        sys.exit(f"Could not read the last commit of {PYLINT_URL}: {output!r}")
    new = match.group()
    old = PYLINT_SHA_PATH.read_text(encoding="utf-8").strip()
    if new == old:
        print(f"The primer already uses the last commit of pylint, {old}.")
        return
    PYLINT_SHA_PATH.write_text(f"{new}\n", encoding="utf-8")
    print(f"The primer now uses pylint {new} instead of {old}.")
    print(f"Changes in pylint: {PYLINT_URL}/compare/{old}...{new}")


if __name__ == "__main__":
    main()
