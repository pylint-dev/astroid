# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Skip the memory tests when ``pytest-memray`` is not installed.

They are slow and only meaningful with ``pytest --memray``, which the memory
workflow runs. Without this guard ``pytest tests/`` would run them with their
``limit_memory`` marker ignored.
"""

try:
    import pytest_memray  # noqa: F401  # pylint: disable=unused-import
except ImportError:
    collect_ignore_glob = ["test_*.py"]
