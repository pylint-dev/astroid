# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Functional tests: python files whose comments say what astroid must find.

Each ``.py`` file under ``tests/functional`` is parsed by astroid. A comment
at the end of a line is about the statement on that line (for an expression
statement, the expression). It is a path from that node, then a pattern for
what the path leads to, written like after ``case`` in a ``match`` statement::

    Cat().speak()  # inferred: Const(value='meow')
    x = foo(1, 2)  # value.args[0].inferred: Const(value=1)  # value.func.name: 'foo'
    class Kitten(Cat): ...  # mro: ['kitten.Kitten', 'kitten.Cat', 'builtins.object']

A pattern says as much or as little as the test is about: ``Const()`` for
any constant, ``ClassDef(name='Cat')``, ``[Const(value=1), *_]`` for a list
starting with one, ``_`` for anything. It can use the classes of
``astroid.nodes``, the objects inference returns (``Instance``,
``BoundMethod``...), the errors (``InferenceError()``) and
``util.Uninferable``. A bare name is refused: ``case Uninferable:`` would
match anything.

A step of the path is an attribute (``value``), an index (``args[0]``) or a
call with plain arguments (``lookup('x')``). ``inferred`` is a step too: the
path goes on for every inferred result. One result is matched as it is,
several as a list matched in any order: the order of inference is not
checked. Used first on the assignment of one name, it infers that name.
``match`` alone is the node of the line itself::

    apple: int = 5  # match: AnnAssign(target=AssignName(name='apple'), simple=1)

Some last steps give a shorter answer than the API they are named after:

- ``mro``, ``ancestors``, ``metaclass``: qualified names
- ``slots``, ``locals``, ``instance_attrs``, ``argnames``: names
- ``position``: ``[line, column, end_line, end_column]``
- ``as_string``, ``args``: the source code
- ``getattr(color)``: where an attribute is defined, in any order

A step that fails leads to its error (``AttributeInferenceError()``). To
check a part of a line that no path reaches, wrap it in ``__(...)``, like
for ``astroid.extract_node``.

A comment can be about another line, like in pylint: ``# +1: inferred: ...``
is about the next line, ``# -1:`` about the line above. Checks that do not fit
at the end of their line go above it, one per line.

To add a check, write the path with nothing after the colon and run
``pytest --remaster``: a pattern is filled in, for you to review. It says
everything about a constant, a container or a short expression, and the name
of a class, a function or an instance. A pattern that matches is never
rewritten, so one made looser or more precise by hand stays as it is. In one
that does not, only the parts that differ are rewritten, and the comment goes
at the end of its line when it fits in 100 columns.

Like in the functional tests of pylint, what is expected can depend on the
interpreter:

- on one line, with a condition before the path:
  ``# <3.14: inferred: Const(value=1)  # >=3.14: inferred: Const(value=2)``
- for a whole file, with a ``.rc`` file next to it holding a
  ``[testoptions]`` section: ``min_pyver``, ``max_pyver``, ``requires``,
  ``except_implementations`` and ``exclude_platforms``.
"""

from __future__ import annotations

import ast
import configparser
import functools
import platform
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pytest_remaster import (
    CaseData,
    GoldenMaster,
    InlineLine,
    any_order,
    discover_test_files,
    pattern_matcher,
    pattern_namespace,
    pattern_serializer,
)

from astroid import bases, exceptions, nodes, objects, parse, util
from astroid.builder import _extract_expressions, _find_statement_by_line
from astroid.const import Context
from astroid.exceptions import AstroidError, InferenceError

CASES_DIR = Path(__file__).parent / "functional"


def _inferable(node: nodes.NodeNG) -> nodes.NodeNG:
    """``apple = 1  # inferred: Const(value=1)`` is about the name being assigned."""
    if isinstance(node, nodes.Assign) and len(node.targets) == 1:
        target = node.targets[0]
    elif isinstance(node, nodes.AnnAssign):
        target = node.target
    else:
        return node
    return target if isinstance(target, nodes.AssignName) else node


def _qnames(found) -> list[str]:
    return [str(node.qname()) for node in found]


def _metaclass(inferred) -> str | None:
    metaclass = inferred.metaclass()
    return None if metaclass is None else str(metaclass.qname())


def _slots(inferred) -> list[str] | None:
    slots = inferred.slots()
    return None if slots is None else [slot.value for slot in slots]


def _getattr(answerer, name: str) -> list[Any]:
    # Sorted: the order of what ``getattr`` returns depends on what astroid
    # analysed before in the same process.
    return any_order(answerer.getattr(name))


def _args(answerer) -> str:
    args = answerer.args
    if isinstance(args, nodes.Arguments):
        return str(args.as_string())
    return ", ".join(arg.as_string() for arg in args)


def _ask(question, answerer, *arguments: str) -> Any:
    """Ask *question* to one node or inferred result.

    An error is the answer when there is one (``InconsistentMroError()``).
    """
    if isinstance(answerer, util.UninferableBase):
        return answerer
    try:
        return question(answerer, *arguments)
    except (AstroidError, AttributeError, NotImplementedError, TypeError) as exc:
        return exc


# Last steps of a path giving a shorter answer than the API they are named after.
QUESTIONS = {
    "mro": lambda answerer: _qnames(answerer.mro()),
    "ancestors": lambda answerer: _qnames(answerer.ancestors()),
    "metaclass": _metaclass,
    "slots": _slots,
    "locals": lambda answerer: sorted(answerer.locals),
    "instance_attrs": lambda answerer: sorted(answerer.instance_attrs),
    "bool_value": lambda answerer: answerer.bool_value(),
    "as_string": lambda answerer: answerer.as_string(),
    "position": lambda node: (
        node.lineno,
        node.col_offset,
        node.end_lineno,
        node.end_col_offset,
    ),
    "args": _args,
    "argnames": lambda answerer: answerer.argnames(),
}
# The same, taking the name of an attribute: ``getattr(color)``.
LOOKUPS = {"getattr": _getattr}

_STEP = r"[A-Za-z_]\w*(?:\([^()#]*\)|\[[^\]\[#]*\])*"
# What the key of a comment looks like: a path of attributes, indexes and calls.
# Comments for other tools (``# type: ignore``) are not expectations.
KEY_PATTERN = (
    r"(?!(?:type|pylint|noqa|fmt|mypy|pyright|ruff|isort|pragma)\b)"
    rf"{_STEP}(?:\.{_STEP})*"
)

# The names a pattern can use, and the only ones: the builtin classes, what
# ``from astroid.nodes import *`` gives, the objects inference returns, the
# errors, and ``util`` for ``util.Uninferable``.
NAMESPACE = pattern_namespace(
    util, exceptions, objects, bases, nodes, util=util, Context=Context
)
MATCHER = pattern_matcher(NAMESPACE)

# What says enough about a node that is not written with its children.
_NAMES = ("name", "attrname", "modname", "op")


def _class(found: object) -> str:
    """Return the name a pattern can use for the class of *found*."""
    return next(
        cls.__name__
        for cls in type(found).__mro__
        if NAMESPACE.get(cls.__name__) is cls
    )


def _field(found: object, name: str) -> object:
    try:
        return getattr(found, name, None)
    except AstroidError:
        return None


def _keywords(found: object, names: tuple[str, ...]) -> str:
    """Write the fields *names* of *found* as the keywords of a class pattern."""
    keywords = []
    for name in names:
        value = _field(found, name)
        if value is None or (
            isinstance(value, (list, tuple)) and all(item is None for item in value)
        ):
            continue  # nothing there: say nothing
        keywords.append(f"{name}={to_pattern(value)}")
    return ", ".join(keywords)


def _node_pattern(found: nodes.NodeNG | bases.Proxy) -> str:
    cls = _class(found)
    if isinstance(found, (nodes.Const, nodes.EvaluatedObject)):
        return f"{cls}(value={to_pattern(found.value)})"
    if isinstance(found, nodes.BaseContainer):
        return f"{cls}(elts={to_pattern(found.elts)})"
    if isinstance(found, nodes.Dict):
        return f"{cls}(items={to_pattern(found.items)})"
    whole = isinstance(found, nodes.NodeNG) and not isinstance(
        found, (nodes.LocalsDictNodeNG, bases.Proxy)
    )
    if whole:
        text = found.as_string()
        whole = "\n" not in text and len(text) <= 60
    if whole:
        # A short expression is written with its children: one comment says it all.
        return f"{cls}({_keywords(found, found._other_fields + found._astroid_fields)})"
    names = tuple(name for name in _NAMES if isinstance(_field(found, name), str))
    keywords = _keywords(found, names)
    parent = _field(found, "parent")
    if keywords and isinstance(parent, (nodes.ClassDef, nodes.FunctionDef)):
        # A method is told from another one of the same name by its class.
        keywords += f", parent={_class(parent)}(name={parent.name!r})"
    return f"{cls}({keywords})"


def _astroid_pattern(found: object, _: object) -> str | None:
    """Write what astroid finds; the rest is left to ``pattern_serializer``."""
    if isinstance(found, util.UninferableBase):
        return "util.Uninferable"
    if isinstance(found, (nodes.NodeNG, bases.Proxy)):
        return _node_pattern(found)
    assert isinstance(found, type) or not callable(
        found
    ), f"{found!r} is a method: call it, with ()"
    return None


# What ``--remaster`` writes in a comment. It says everything about a
# constant, a container or a short expression, and only the name of a class,
# a function or an instance: narrow the path, or write the pattern by hand,
# to say more.
to_pattern = pattern_serializer(NAMESPACE, _astroid_pattern)


def _literal(argument: ast.expr) -> object:
    if isinstance(argument, ast.Name):
        return argument.id  # a bare word is text: getattr(color)
    if isinstance(argument, ast.Slice):
        bounds = (argument.lower, argument.upper, argument.step)
        return slice(*(None if b is None else ast.literal_eval(b) for b in bounds))
    return ast.literal_eval(argument)


def _steps(key: str) -> list[tuple[str, Any]]:
    """Split ``value.args[0].inferred`` in attribute, index and call steps."""

    def walk(expression: ast.expr) -> list[tuple[str, Any]]:
        if isinstance(expression, ast.Name):
            return [("attr", expression.id)]
        if isinstance(expression, ast.Attribute):
            return [*walk(expression.value), ("attr", expression.attr)]
        if isinstance(expression, ast.Subscript):
            return [*walk(expression.value), ("index", _literal(expression.slice))]
        if isinstance(expression, ast.Call) and not expression.keywords:
            arguments = [_literal(argument) for argument in expression.args]
            return [*walk(expression.func), ("call", arguments)]
        raise ValueError(f"cannot read the comment key {key!r}")

    return walk(ast.parse(key, mode="eval").body)


def _step(item: Any, kind: str, value: Any) -> Any:
    try:
        if kind == "attr":
            return getattr(item, value)
        if kind == "index":
            return item[value]
        return item(*value)
    except (
        AstroidError,
        AttributeError,
        IndexError,
        KeyError,
        NotImplementedError,
        StopIteration,
        TypeError,
    ) as exc:
        return exc


def _infer(item: Any, first: bool) -> list[Any]:
    results: list[Any] = []
    try:
        for inferred in (_inferable(item) if first else item).infer():
            results.append(inferred)
    except (InferenceError, AttributeError) as exc:
        results.append(exc)
    return results


def _infers(name: object) -> bool:
    """Whether the method called *name* yields inferred results."""
    return str(name).lstrip("_").startswith(("infer", "igetattr"))


def _drain(results: Iterator[Any]) -> list[Any]:
    drained: list[Any] = []
    try:
        for result in results:
            drained.append(result)
    except AstroidError as exc:
        drained.append(exc)
    return drained


def _matchable(found: Any) -> Any:
    """Return *found* as something a pattern can describe in full."""
    if isinstance(found, (set, frozenset)):
        return any_order(found)  # there is no pattern for a set
    return list(found) if isinstance(found, Iterator) else found


def follow(node: nodes.NodeNG, key: str) -> Any:
    """Follow the path *key* from *node* and return where it leads."""
    steps = _steps(key)
    if steps[0] == ("attr", "match"):
        del steps[0]  # ``# match: Assign(...)`` is about the node itself
        if not steps:
            return node
    question, arguments = None, ()
    last = steps[-1]
    if last[0] == "attr" and last[1] in QUESTIONS:
        question = QUESTIONS[steps.pop()[1]]
    elif last == ("call", []) and len(steps) > 1 and steps[-2][1] in QUESTIONS:
        question = QUESTIONS[steps[-2][1]]  # mro() reads like mro
        del steps[-2:]
    elif last[0] == "call" and len(steps) > 1 and steps[-2][1] in LOOKUPS:
        arguments = tuple(str(argument) for argument in last[1]) or ("",)
        question = LOOKUPS[steps[-2][1]]
        del steps[-2:]

    found, several, ordered = [node], False, True
    for index, (kind, value) in enumerate(steps):
        reached: list[Any] = []
        for item in found:
            if isinstance(item, BaseException):
                reached.append(item)
            elif (kind, value) == ("attr", "inferred"):
                several, ordered = True, False
                reached.extend(_infer(item, first=index == 0))
            elif isinstance(result := _step(item, kind, value), Iterator):
                # igetattr(), infer_call_result()...: the path goes on for each result
                several = True
                ordered = ordered and not _infers(steps[index - 1][1])
                reached.extend(_drain(result))
            else:
                reached.append(result)
        found = reached

    def answer(item: Any) -> Any:
        if not isinstance(item, BaseException) and question:
            item = _ask(question, item, *arguments)
        return _matchable(item)

    answers = [answer(item) for item in found]
    if len(answers) == 1:
        return answers[0]
    # The order astroid infers in is not part of what is checked.
    return answers if ordered or not several else any_order(answers)


def node_on_line(
    module: nodes.Module, wrapped: dict[int, list[nodes.NodeNG]], line: InlineLine
) -> nodes.NodeNG:
    """Return the node the comment of *line* is about."""
    if line.lineno in wrapped:
        (node,) = wrapped[line.lineno]  # one __() per line
        return node
    statement = _find_statement_by_line(module, line.lineno)
    assert statement is not None, f"{line.path}:{line.lineno}: no statement here"
    return statement.value if isinstance(statement, nodes.Expr) else statement


@functools.lru_cache(maxsize=1)
def load(text: str, name: str) -> tuple[nodes.Module, dict[int, list[nodes.NodeNG]]]:
    """Parse *text*, once for each version of a file: remaster may move lines."""
    module = parse(text, module_name=name)
    wrapped: dict[int, list[nodes.NodeNG]] = {}
    for node in _extract_expressions(module):
        wrapped.setdefault(node.lineno, []).append(node)
    return module, wrapped


CASES = [
    case for case in discover_test_files(CASES_DIR, "*.py") if case.id != "conftest.py"
]


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(digit) for digit in text.split("."))


def _names(text: str) -> list[str]:
    return [name.strip() for name in text.split(",") if name.strip()]


def skip_unless_supported(path: Path) -> None:
    """Skip the test when the ``.rc`` file of *path* rules out this interpreter."""
    parser = configparser.ConfigParser()
    parser.add_section("testoptions")
    parser.read(path.with_suffix(".rc"))
    options = dict(parser.items("testoptions"))
    known = {
        "min_pyver",
        "max_pyver",
        "requires",
        "except_implementations",
        "exclude_platforms",
    }
    assert options.keys() <= known, f"[testoptions] can only contain {known}"
    if sys.version_info < _version(
        options.get("min_pyver", "2.5")
    ) or sys.version_info > _version(options.get("max_pyver", "4.0")):
        pytest.skip("Test cannot run with this Python version.")
    missing = []
    for requirement in _names(options.get("requires", "")):
        try:
            __import__(requirement)
        except ImportError:
            missing.append(requirement)
    if missing:
        pytest.skip(f"Requires {','.join(missing)} to be present.")
    if platform.python_implementation() in _names(
        options.get("except_implementations", "")
    ):
        pytest.skip(f"Test cannot run with {platform.python_implementation()}.")
    if sys.platform.lower() in _names(options.get("exclude_platforms", "")):
        pytest.skip(f"Test cannot run on platform {sys.platform!r}")


@pytest.mark.parametrize("case", CASES)
def test_functional(case: CaseData, golden_master: GoldenMaster) -> None:
    skip_unless_supported(case.input)
    golden_master.check_inline(
        case.input,
        follow,
        key_pattern=KEY_PATTERN,
        serializer=to_pattern,
        matcher=MATCHER,
        max_width=100,
        runner=lambda line: node_on_line(
            *load(line.path.read_text(encoding="utf-8"), line.path.stem), line
        ),
    )
