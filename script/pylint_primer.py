# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Write the comment that pylint's primer would post for an astroid change.

Pylint's primer lints open source projects with two versions of pylint and
lists the messages that differ. Here pylint stays the same and astroid changes:
the projects are linted once with the base astroid and once with the new one.

Example, from an astroid checkout with pylint cloned next to it:

    python script/pylint_primer.py --pylint ../pylint

The comment is printed and saved in ``<workdir>/tests/.pylint_primer_tests/comment.txt``.
The python that runs this script must have pylint's test requirements installed
(``pip install -r requirements_test.txt`` in the pylint checkout), or pass another
one with ``--python``.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tarfile
from io import BytesIO
from pathlib import Path

ASTROID = Path(__file__).resolve().parent.parent
PYLINT_SHA = ASTROID / ".github" / "primer_pylint_sha.txt"
"""The commit of pylint that the primer uses in the continuous integration."""
PRIMER_DIRECTORY = Path("tests") / ".pylint_primer_tests"
"""Where pylint's primer reads and writes, relative to the working directory."""

RUN_PRIMER = """
import sys
from pathlib import Path
from pylint.testutils._primer.primer import Primer
Primer(Path(sys.argv.pop(1)), Path(sys.argv.pop(1))).run()
"""


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ASTROID, check=True, capture_output=True, text=True
    ).stdout.strip()


def check_pylint_commit(pylint: Path) -> None:
    """Warn if pylint is not at the commit used in the continuous integration."""
    pinned = PYLINT_SHA.read_text(encoding="utf-8").strip()
    actual = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=pylint,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if actual != pinned:
        print(
            f"Warning: {pylint} is at {actual[:8]}, the continuous integration uses"
            f" {pinned[:8]}. For the same result: git -C {pylint} checkout {pinned}",
            file=sys.stderr,
        )


def export_astroid(ref: str, destination: Path) -> str:
    """Write the astroid package of ref in destination, return its commit."""
    commit = git("rev-parse", ref)
    marker = destination / ".commit"
    if marker.is_file() and marker.read_text(encoding="utf-8") == commit:
        return commit
    archive = subprocess.run(
        ["git", "archive", commit, "astroid"],
        cwd=ASTROID,
        check=True,
        capture_output=True,
    ).stdout
    if destination.exists():
        subprocess.run(["rm", "-rf", str(destination)], check=True)
    destination.mkdir(parents=True)
    with tarfile.open(fileobj=BytesIO(archive)) as tar:
        tar.extractall(destination, filter="data")
    marker.write_text(commit, encoding="utf-8")
    return commit


def write_packages(pylint: Path, workdir: Path, names: list[str] | None) -> Path:
    """Write the list of packages to prime, return its path."""
    source = pylint / "tests" / "primer" / "packages_to_prime.json"
    packages = json.loads(source.read_text(encoding="utf-8"))
    if names:
        if unknown := sorted(set(names) - set(packages)):
            sys.exit(f"Unknown packages: {unknown}. Known: {sorted(packages)}")
        packages = {name: packages[name] for name in names}
    path = workdir / "packages_to_prime.json"
    path.write_text(json.dumps(packages), encoding="utf-8")
    return path


def link_clones(clones_from: Path, primer_directory: Path) -> None:
    """Reuse the projects already cloned in another primer directory."""
    for owner in clones_from.iterdir():
        target = primer_directory / owner.name
        if owner.is_dir() and not target.exists():
            target.symlink_to(owner.resolve(), target_is_directory=True)


class Primer:
    def __init__(self, python: str, pylint: Path, workdir: Path, packages: Path):
        self.python = python
        self.pylint = pylint
        self.workdir = workdir
        self.packages = packages

    def start(self, astroid: Path, *args: str) -> subprocess.Popen[bytes]:
        """Start a primer command with the given astroid."""
        env = os.environ | {"PYTHONPATH": f"{astroid}{os.pathsep}{self.pylint}"}
        command = [
            self.python,
            "-c",
            RUN_PRIMER,
            str(PRIMER_DIRECTORY),
            str(self.packages),
            *args,
        ]
        return subprocess.Popen(command, cwd=self.workdir, env=env)

    def output(self, kind: str) -> Path:
        version = subprocess.run(
            [self.python, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        # No extension: that is how the primer names a run without batches.
        return PRIMER_DIRECTORY / f"output_{version}_{kind}"


def wait(processes: dict[str, subprocess.Popen[bytes]]) -> None:
    for name, process in processes.items():
        if process.wait():
            sys.exit(f"The primer failed for {name}, see the log above.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", maxsplit=1)[0])
    parser.add_argument(
        "--pylint", type=Path, required=True, help="Path of a pylint checkout."
    )
    parser.add_argument(
        "--base",
        help="Astroid revision to compare with. Default: where --new left main.",
    )
    parser.add_argument(
        "--new", default="HEAD", help="Astroid revision to check. Default: HEAD."
    )
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python with pylint's test requirements. Default: the current one.",
    )
    parser.add_argument(
        "--workdir",
        type=Path,
        default=Path.home() / ".cache" / "astroid-pylint-primer",
        help="Where projects are cloned and results written.",
    )
    parser.add_argument(
        "--clones-from",
        type=Path,
        help="A primer directory with projects already cloned, to link instead"
        " of cloning again, like <pylint>/tests/.pylint_primer_tests.",
    )
    parser.add_argument(
        "--packages",
        help="Comma separated names of the packages to prime. Default: all.",
    )
    parser.add_argument(
        "--parallel",
        action="store_true",
        help="Lint with both astroid at the same time: faster, uses twice the memory.",
    )
    args = parser.parse_args()

    pylint = args.pylint.resolve()
    check_pylint_commit(pylint)
    workdir = args.workdir.resolve()
    (workdir / PRIMER_DIRECTORY).mkdir(parents=True, exist_ok=True)
    if args.clones_from:
        link_clones(args.clones_from, workdir / PRIMER_DIRECTORY)

    base = args.base or git("merge-base", args.new, "origin/main")
    astroid_base = workdir / "astroid-base"
    astroid_new = workdir / "astroid-new"
    base_commit = export_astroid(base, astroid_base)
    new_commit = export_astroid(args.new, astroid_new)
    print(f"Comparing astroid {new_commit[:8]} with {base_commit[:8]}")

    names = args.packages.split(",") if args.packages else None
    primer = Primer(
        args.python, pylint, workdir, write_packages(pylint, workdir, names)
    )
    wait({"prepare": primer.start(astroid_base, "prepare", "--clone", "--check")})

    runs = {"main": astroid_base, "pr": astroid_new}
    if args.parallel:
        wait(
            {
                kind: primer.start(astroid, "run", f"--type={kind}")
                for kind, astroid in runs.items()
            }
        )
    else:
        for kind, astroid in runs.items():
            wait({kind: primer.start(astroid, "run", f"--type={kind}")})

    wait(
        {
            "compare": primer.start(
                astroid_new,
                "compare",
                f"--commit={new_commit}",
                f"--base-file={primer.output('main')}",
                f"--new-file={primer.output('pr')}",
            )
        }
    )
    comment = workdir / PRIMER_DIRECTORY / "comment.txt"
    print(f"\n{'=' * 80}\n{comment.read_text(encoding='utf-8')}")
    print(f"Comment saved in {comment}")


if __name__ == "__main__":
    main()
