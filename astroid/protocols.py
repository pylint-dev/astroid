# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""This module contains a set of functions to handle python protocols for nodes
where it makes sense.
"""

from __future__ import annotations

import collections
import itertools
import operator as operator_mod
from collections.abc import Callable, Generator, Iterator, Sequence
from typing import TYPE_CHECKING, Any, TypeVar

from astroid import bases, decorators, nodes, util
from astroid.builder import extract_node
from astroid.const import Context
from astroid.context import InferenceContext, copy_context
from astroid.exceptions import (
    AstroidIndexError,
    AstroidTypeError,
    AttributeInferenceError,
    InferenceError,
    NoDefault,
)
from astroid.nodes import node_classes
from astroid.typing import (
    ConstFactoryResult,
    InferenceResult,
    SuccessfulInferenceResult,
)

if TYPE_CHECKING:
    _TupleListNodeT = TypeVar("_TupleListNodeT", nodes.Tuple, nodes.List)

_CONTEXTLIB_MGR = "contextlib.contextmanager"
_CONTEXTLIB_ASYNC_MGR = "contextlib.asynccontextmanager"

_UNARY_OPERATORS: dict[str, Callable[[Any], Any]] = {
    "+": operator_mod.pos,
    "-": operator_mod.neg,
    "~": operator_mod.invert,
    "not": operator_mod.not_,
}


def _infer_unary_op(obj: Any, op: str) -> ConstFactoryResult:
    """Perform unary operation on `obj`, unless it is `NotImplemented`.

    Can raise TypeError if operation is unsupported.
    """
    if obj is NotImplemented:
        value = obj
    else:
        func = _UNARY_OPERATORS[op]
        value = func(obj)
    return nodes.const_factory(value)


def tuple_infer_unary_op(self, op):
    return _infer_unary_op(tuple(self.elts), op)


def list_infer_unary_op(self, op):
    return _infer_unary_op(self.elts, op)


def set_infer_unary_op(self, op):
    return _infer_unary_op(set(self.elts), op)


def const_infer_unary_op(self, op):
    return _infer_unary_op(self.value, op)


def dict_infer_unary_op(self, op):
    return _infer_unary_op(dict(self.items), op)


# Binary operations

BIN_OP_IMPL = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "/": lambda a, b: a / b,
    "//": lambda a, b: a // b,
    "*": lambda a, b: a * b,
    "**": lambda a, b: a**b,
    "%": lambda a, b: a % b,
    "&": lambda a, b: a & b,
    "|": lambda a, b: a | b,
    "^": lambda a, b: a ^ b,
    "<<": lambda a, b: a << b,
    ">>": lambda a, b: a >> b,
    "@": operator_mod.matmul,
}
for _KEY, _IMPL in list(BIN_OP_IMPL.items()):
    BIN_OP_IMPL[_KEY + "="] = _IMPL


# Size above which inference does not build a str, bytes, int, list or tuple
# (from *, +, << or %), and yields Uninferable instead. Tests lower it to
# exercise the guards with small values, so it is read when inferring.
# _old_style_format_too_large assumes it is below 1e9.
_MAX_INFERRED_SIZE = 1e8


def _old_style_format_too_large(template: str | bytes, values: object) -> bool:
    """Whether ``template % values`` would exceed ``_MAX_INFERRED_SIZE``.

    Walks the conversion specifiers the way CPython parses them, resolving
    ``*`` width/precision fields from the positional arguments.
    """
    if isinstance(template, bytes):
        template = template.decode("latin-1")
    if isinstance(values, dict):
        args: tuple[object, ...] = ()
    elif isinstance(values, tuple):
        args = values
    else:
        args = (values,)
    index = 0  # next positional argument
    i, end = 0, len(template)
    while i < end:
        if template[i] != "%":
            i += 1
            continue
        i += 1
        if i < end and template[i] == "(":
            # Skip the mapping key, counting nested parentheses like CPython.
            depth, i = 1, i + 1
            while i < end and depth:
                if template[i] == "(":
                    depth += 1
                elif template[i] == ")":
                    depth -= 1
                i += 1
        while i < end and template[i] in "#0- +":
            i += 1
        for dot in ("", "."):  # width, then precision
            if dot:
                if i >= end or template[i] != ".":
                    break
                i += 1
            if i < end and template[i] == "*":
                i += 1
                if index < len(args):
                    star = args[index]
                    index += 1
                    # A negative width means left-justify with that magnitude.
                    if isinstance(star, int) and abs(star) > _MAX_INFERRED_SIZE:
                        return True
            else:
                start = i
                while i < end and "0" <= template[i] <= "9":
                    i += 1
                digits = template[start:i]
                # len > 9 already exceeds the cap and avoids int() choking.
                if digits and (len(digits) > 9 or int(digits) > _MAX_INFERRED_SIZE):
                    return True
        while i < end and template[i] in "hlL":
            i += 1
        if i < end:
            if template[i] != "%":
                index += 1  # the conversion itself consumes an argument
            i += 1
    return False


@decorators.yes_if_nothing_inferred
def const_infer_binary_op(
    self: nodes.Const,
    opnode: nodes.AugAssign | nodes.BinOp,
    operator: str,
    other: InferenceResult,
    context: InferenceContext,
    _: SuccessfulInferenceResult,
) -> Generator[ConstFactoryResult | util.UninferableBase]:
    not_implemented = nodes.Const(NotImplemented)
    if isinstance(other, nodes.Const):
        if (
            operator == "**"
            and isinstance(self.value, (int, float))
            and isinstance(other.value, (int, float))
            and (self.value > 1e5 or other.value > 1e5)
        ):
            yield not_implemented
            return
        # Repeating a str/bytes by a large count ("x" * n or n * "x") would
        # eagerly build the whole object, the same way list/tuple repetition
        # is bounded in _multiply_seq_by_int. Don't materialize it.
        if operator == "*":
            sequence, count = self.value, other.value
            if isinstance(sequence, int) and isinstance(count, (str, bytes)):
                sequence, count = count, sequence
            if (
                isinstance(sequence, (str, bytes))
                and isinstance(count, int)
                and len(sequence) * count > _MAX_INFERRED_SIZE
            ):
                yield util.Uninferable
                return
        # Left-shifting by a large amount builds an enormous int, the integer
        # analog of the ** guard above.
        if (
            operator == "<<"
            and isinstance(self.value, int)
            and isinstance(other.value, int)
            and other.value > _MAX_INFERRED_SIZE
        ):
            yield util.Uninferable
            return
        # Don't materialize an overly large str/bytes concatenation.
        if (
            operator == "+"
            and isinstance(self.value, (str, bytes))
            and isinstance(other.value, type(self.value))
            and len(self.value) + len(other.value) > _MAX_INFERRED_SIZE
        ):
            yield util.Uninferable
            return
        # An oversized width or precision ("%1000000000d" % 1) would
        # materialize the whole interpolation, like the repetition above.
        if (
            operator in {"%", "%="}
            and isinstance(self.value, (str, bytes))
            and _old_style_format_too_large(self.value, other.value)
        ):
            yield util.Uninferable
            return
        try:
            impl = BIN_OP_IMPL[operator]
            try:
                yield nodes.const_factory(impl(self.value, other.value))
            except TypeError:
                # ArithmeticError is not enough: float >> float is a TypeError
                yield not_implemented
            except Exception:  # pylint: disable=broad-except
                yield util.Uninferable
        except TypeError:
            yield not_implemented
    elif isinstance(self.value, str) and operator == "%":
        # TODO(cpopa): implement string interpolation later on.
        yield util.Uninferable
    else:
        yield not_implemented


def _multiply_seq_by_int(
    self: _TupleListNodeT,
    opnode: nodes.AugAssign | nodes.BinOp,
    value: int,
    context: InferenceContext,
) -> _TupleListNodeT:
    node = self.__class__(parent=opnode)
    if not (value > 0 and self.elts):
        node.elts = []
        return node
    if len(self.elts) * value > _MAX_INFERRED_SIZE:
        node.elts = [util.Uninferable]
        return node
    filtered_elts = (
        util.safe_infer(elt, context) or util.Uninferable
        for elt in self.elts
        if not isinstance(elt, util.UninferableBase)
    )
    node.elts = list(filtered_elts) * value
    return node


def _infer_sequence_elements(
    elts: Sequence[InferenceResult], context: InferenceContext
) -> Iterator[SuccessfulInferenceResult]:
    for elt in elts:
        inferred = util.safe_infer(elt, context)
        if inferred is None or isinstance(inferred, util.UninferableBase):
            yield node_classes.UNATTACHED_UNKNOWN
        else:
            yield inferred


@decorators.yes_if_nothing_inferred
def tl_infer_binary_op(
    self: _TupleListNodeT,
    opnode: nodes.AugAssign | nodes.BinOp,
    operator: str,
    other: InferenceResult,
    context: InferenceContext,
    method: SuccessfulInferenceResult,
) -> Generator[_TupleListNodeT | nodes.Const | util.UninferableBase]:
    """Infer a binary operation on a tuple or list.

    The instance on which the binary operation is performed is a tuple
    or list. This refers to the left-hand side of the operation, so:
    'tuple() + 1' or '[] + A()'
    """
    from astroid import helpers  # pylint: disable=import-outside-toplevel

    # For tuples and list the boundnode is no longer the tuple or list instance
    context.boundnode = None
    not_implemented = nodes.Const(NotImplemented)
    # "+=" only reaches here for lists: tuples have no __iadd__, so the
    # augmented flow falls back to "+" for them. list.__iadd__ accepts a
    # tuple, unlike list.__add__.
    if (isinstance(other, self.__class__) and operator == "+") or (
        isinstance(other, (nodes.List, nodes.Tuple)) and operator == "+="
    ):
        # Don't build (and infer every element of) an overly large sequence.
        if len(self.elts) + len(other.elts) > _MAX_INFERRED_SIZE:
            yield util.Uninferable
            return
        node = self.__class__(parent=opnode)
        node.elts = list(
            itertools.chain(
                _infer_sequence_elements(self.elts, context),
                _infer_sequence_elements(other.elts, context),
            )
        )
        yield node
    elif isinstance(other, nodes.Const) and operator == "*":
        if not isinstance(other.value, int):
            yield not_implemented
            return
        yield _multiply_seq_by_int(self, opnode, other.value, context)
    elif isinstance(other, bases.Instance) and operator == "*":
        # Verify if the instance supports __index__.
        as_index = helpers.class_instance_as_index(other)
        if not as_index:
            yield util.Uninferable
        elif not isinstance(as_index.value, int):  # pragma: no cover
            # already checked by class_instance_as_index() but faster than casting
            raise AssertionError("Please open a bug report.")
        else:
            yield _multiply_seq_by_int(self, opnode, as_index.value, context)
    else:
        yield not_implemented


@decorators.yes_if_nothing_inferred
def instance_class_infer_binary_op(
    self: nodes.ClassDef,
    opnode: nodes.AugAssign | nodes.BinOp,
    operator: str,
    other: InferenceResult,
    context: InferenceContext,
    method: SuccessfulInferenceResult,
) -> Generator[InferenceResult]:
    return method.infer_call_result(self, context)


# assignment ##################################################################
# pylint: disable-next=pointless-string-statement
"""The assigned_stmts method is responsible to return the assigned statement
(e.g. not inferred) according to the assignment type.

The `assign_path` argument is used to record the lhs path of the original node.
For instance if we want assigned statements for 'c' in 'a, (b,c)', assign_path
will be [1, 1] once arrived to the Assign node.

The `context` argument is the current inference context which should be given
to any intermediary inference necessary.
"""


def _resolve_looppart(parts, assign_path, context):
    """Recursive function to resolve multiple assignments on loops."""
    assign_path = assign_path[:]
    index = assign_path.pop(0)
    for part in parts:
        if isinstance(part, util.UninferableBase):
            continue
        if not hasattr(part, "itered"):
            continue
        try:
            itered = part.itered()
        except TypeError:
            continue
        try:
            if isinstance(itered[index], (nodes.Const, nodes.Name)):
                itered = [part]
        except IndexError:
            pass
        for stmt in itered:
            index_node = nodes.Const(index)
            try:
                assigned = stmt.getitem(index_node, context)
            except (AttributeError, AstroidTypeError, AstroidIndexError):
                continue
            if not assign_path:
                # we achieved to resolved the assignment path,
                # don't infer the last part
                yield assigned
            elif isinstance(assigned, util.UninferableBase):
                break
            else:
                # we are not yet on the last part of the path
                # search on each possibly inferred value
                try:
                    yield from _resolve_looppart(
                        assigned.infer(context), assign_path, context
                    )
                except InferenceError:
                    break


@decorators.raise_if_nothing_inferred
def for_assigned_stmts(
    self: nodes.For | nodes.Comprehension,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    if isinstance(self, nodes.AsyncFor) or getattr(self, "is_async", False):
        # Skip inferring of async code for now
        return {
            "node": self,
            "unknown": node,
            "assign_path": assign_path,
            "context": context,
        }
    if assign_path is None:
        for lst in self.iter.infer(context):
            if isinstance(lst, (nodes.Tuple, nodes.List)):
                yield from lst.elts
    else:
        yield from _resolve_looppart(self.iter.infer(context), assign_path, context)
    return {
        "node": self,
        "unknown": node,
        "assign_path": assign_path,
        "context": context,
    }


def sequence_assigned_stmts(
    self: nodes.Tuple | nodes.List,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    if assign_path is None:
        assign_path = []
    try:
        index = self.elts.index(node)  # type: ignore[arg-type]
    except ValueError as exc:
        raise InferenceError(
            "Tried to retrieve a node {node!r} which does not exist",
            node=self,
            assign_path=assign_path,
            context=context,
        ) from exc

    assign_path.insert(0, index)
    return self.parent.assigned_stmts(
        node=self, context=context, assign_path=assign_path
    )


def assend_assigned_stmts(
    self: nodes.AssignName | nodes.AssignAttr,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    return self.parent.assigned_stmts(node=self, context=context)


def _arguments_infer_argname(
    self, name: str | None, context: InferenceContext | None
) -> Generator[InferenceResult]:
    # arguments information may be missing, in which case we can't do anything
    # more
    from astroid import arguments  # pylint: disable=import-outside-toplevel

    if not self.arguments:
        yield util.Uninferable
        return

    args = [arg for arg in self.arguments if arg.name not in [self.vararg, self.kwarg]]
    functype = self.parent.type
    # first argument of instance/class method
    if (
        args
        and getattr(self.arguments[0], "name", None) == name
        and functype != "staticmethod"
    ):
        cls = self.parent.parent.scope()
        is_metaclass = isinstance(cls, nodes.ClassDef) and cls.type == "metaclass"
        # If this is a metaclass, then the first argument will always
        # be the class, not an instance.
        if (
            context
            and context.boundnode
            and isinstance(context.boundnode, bases.Instance)
        ):
            bound_cls = context.boundnode._proxied
            if not isinstance(cls, nodes.ClassDef) or bound_cls.is_subtype_of(
                cls.qname()
            ):
                cls = bound_cls
        if is_metaclass or functype == "classmethod":
            yield cls
            return
        if functype == "method":
            yield cls.instantiate_class()
            return

    if context and context.callcontext:
        callee = context.callcontext.callee
        while hasattr(callee, "_proxied"):
            callee = callee._proxied
        if getattr(callee, "name", None) == self.parent.name:
            call_site = arguments.CallSite(context.callcontext, context.extra_context)
            yield from call_site.infer_argument(self.parent, name, context)
            return

    if name == self.vararg:
        vararg = nodes.const_factory(())
        vararg.parent = self
        if not args and self.parent.name == "__init__":
            cls = self.parent.parent.scope()
            vararg.elts = [cls.instantiate_class()]
        yield vararg
        return
    if name == self.kwarg:
        kwarg = nodes.const_factory({})
        kwarg.parent = self
        yield kwarg
        return
    # if there is a default value, yield it. And then yield Uninferable to reflect
    # we can't guess given argument value
    try:
        context = copy_context(context)
        yield from self.default_value(name).infer(context)
        yield util.Uninferable
    except NoDefault:
        yield util.Uninferable


def arguments_assigned_stmts(
    self: nodes.Arguments,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    from astroid import arguments  # pylint: disable=import-outside-toplevel

    try:
        node_name = node.name  # type: ignore[union-attr]
    except AttributeError:
        # Added to handle edge cases where node.name is not defined.
        # https://github.com/pylint-dev/astroid/pull/1644#discussion_r901545816
        node_name = None  # pragma: no cover

    if context and context.callcontext:
        callee = context.callcontext.callee
        while hasattr(callee, "_proxied"):
            callee = callee._proxied
    else:
        return _arguments_infer_argname(self, node_name, context)
    if node and getattr(callee, "name", None) == node.frame().name:
        # reset call context/name
        callcontext = context.callcontext
        context = copy_context(context)
        context.callcontext = None
        args = arguments.CallSite(callcontext, context=context)
        return args.infer_argument(self.parent, node_name, context)
    return _arguments_infer_argname(self, node_name, context)


@decorators.raise_if_nothing_inferred
def assign_assigned_stmts(
    self: nodes.AugAssign | nodes.Assign | nodes.AnnAssign,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    if (
        not assign_path
        and isinstance(self, nodes.Assign)
        and self.type_annotation is not None
        and _is_stub_ellipsis_assign(self)
    ):
        yield from infer_instance_from_annotation(self.type_annotation, ctx=context)
        return None
    if not assign_path:
        yield self.value
        return None
    yield from _resolve_assignment_parts(
        self.value.infer(context), assign_path, context
    )

    return {
        "node": self,
        "unknown": node,
        "assign_path": assign_path,
        "context": context,
    }


@decorators.raise_if_nothing_inferred
def type_alias_assigned_stmts(
    self: nodes.TypeAlias,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    """The name of a ``type`` statement is bound to a ``typing.TypeAliasType``,
    not to the aliased value.
    """
    # pylint: disable-next=stop-iteration-return
    alias_type = next(node_classes.unpack_infer(extract_node("""
from typing import TypeAliasType
TypeAliasType
""")))
    yield alias_type.instantiate_class()
    return {
        "node": self,
        "unknown": node,
        "assign_path": assign_path,
        "context": context,
    }


def assign_annassigned_stmts(
    self: nodes.AnnAssign,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    if (
        not assign_path
        and self.annotation is not None
        and (
            _is_stub_ellipsis_assign(self)
            or (self.value is None and _is_stub_node(self))
        )
    ):
        yield from infer_instance_from_annotation(self.annotation, ctx=context)
        return
    for inferred in assign_assigned_stmts(self, node, context, assign_path):
        if inferred is None:
            yield util.Uninferable
        else:
            yield inferred


_TYPING_WRAPPERS = frozenset(
    (
        "typing.ClassVar",
        "typing.Final",
        "typing.Annotated",
        "typing_extensions.ClassVar",
        "typing_extensions.Final",
        "typing_extensions.Annotated",
    )
)
_ANNOTATED_WRAPPERS = frozenset(("typing.Annotated", "typing_extensions.Annotated"))

_INFERABLE_TYPING_TYPES = frozenset(("Dict", "FrozenSet", "List", "Set", "Tuple"))


def _is_stub_ellipsis_assign(node: nodes.Assign | nodes.AnnAssign) -> bool:
    """Check if an assignment uses an ellipsis placeholder in a stub."""
    return (
        _is_stub_node(node)
        and isinstance(node.value, node_classes.Const)
        and node.value.value is ...
    )


def _is_stub_node(node: nodes.NodeNG) -> bool:
    """Check if a node belongs to a stub module."""
    root = node.root()
    return isinstance(root, nodes.Module) and root.is_stub


def _unwrap_typing_wrapper(node: nodes.NodeNG) -> nodes.NodeNG:
    """Strip ClassVar/Final/Annotated wrappers from an annotation node."""
    while isinstance(node, nodes.Subscript):
        try:
            wrapper = next(node.value.infer())
        except (InferenceError, StopIteration):
            break
        wrapper_qname = wrapper.qname()
        if wrapper_qname not in _TYPING_WRAPPERS:
            break
        if wrapper_qname in _ANNOTATED_WRAPPERS and isinstance(node.slice, nodes.Tuple):
            node = node.slice.elts[0]
        else:
            node = node.slice
    return node


def _resolve_forward_ref(node: nodes.Const) -> nodes.ClassDef | None:
    """Resolve a string annotation (forward reference) to its ClassDef."""
    _, stmts = node.frame().lookup(node.value)
    if stmts and isinstance(stmts[0], nodes.ClassDef):
        return stmts[0]
    return None


def infer_instance_from_annotation(
    node: nodes.NodeNG, ctx: InferenceContext | None = None
) -> Iterator[InferenceResult]:
    """Infer an instance corresponding to the type annotation represented by node."""
    node = _unwrap_typing_wrapper(node)
    klass = None
    if isinstance(node, nodes.Const) and isinstance(node.value, str):
        klass = _resolve_forward_ref(node)
        if klass is None:
            yield util.Uninferable
            return
    else:
        try:
            klass = next(node.infer(context=ctx))
        except (InferenceError, StopIteration):
            yield util.Uninferable
            return
    if isinstance(klass, nodes.Const) and klass.value is None:
        yield klass
        return
    if not isinstance(klass, nodes.ClassDef):
        yield util.Uninferable
        return
    klass_root = klass.root()
    if klass_root.name in {"typing", "_collections_abc"} or (
        # Distinguish synthetic typing modules from unnamed user modules
        not klass_root.name
        and klass_root is not node.root()
    ):
        if klass.name in _INFERABLE_TYPING_TYPES:
            yield klass.instantiate_class()
        else:
            yield util.Uninferable
    else:
        yield klass.instantiate_class()


def _resolve_assignment_parts(parts, assign_path, context):
    """Recursive function to resolve multiple assignments."""
    assign_path = assign_path[:]
    index = assign_path.pop(0)
    for part in parts:
        assigned = None
        if isinstance(part, nodes.Dict):
            # A dictionary in an iterating context
            try:
                assigned, _ = part.items[index]
            except IndexError:
                return

        elif hasattr(part, "getitem"):
            index_node = nodes.Const(index)
            try:
                assigned = part.getitem(index_node, context)
            except (AstroidTypeError, AstroidIndexError):
                return

        if not assigned:
            return

        if not assign_path:
            # we achieved to resolved the assignment path, don't infer the
            # last part
            yield assigned
        elif isinstance(assigned, util.UninferableBase):
            return
        else:
            # we are not yet on the last part of the path search on each
            # possibly inferred value
            try:
                yield from _resolve_assignment_parts(
                    assigned.infer(context), assign_path, context
                )
            except InferenceError:
                return


@decorators.raise_if_nothing_inferred
def excepthandler_assigned_stmts(
    self: nodes.ExceptHandler,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    from astroid import objects  # pylint: disable=import-outside-toplevel

    def _generate_assigned():
        for assigned in node_classes.unpack_infer(self.type):
            if isinstance(assigned, nodes.ClassDef):
                assigned = objects.ExceptionInstance(assigned)

            yield assigned

    if isinstance(self.parent, node_classes.TryStar):
        # except * handler has assigned ExceptionGroup with caught
        # exceptions under exceptions attribute
        # pylint: disable-next=stop-iteration-return
        eg = next(node_classes.unpack_infer(extract_node("""
from builtins import ExceptionGroup
ExceptionGroup
""")))
        assigned = objects.ExceptionInstance(eg)
        assigned.instance_attrs["exceptions"] = [
            nodes.Tuple.from_elements(_generate_assigned())
        ]
        yield assigned
    else:
        yield from _generate_assigned()
    return {
        "node": self,
        "unknown": node,
        "assign_path": assign_path,
        "context": context,
    }


def _unwrap_method(inferred):
    """Return the function definition behind a (bound) method, if any."""
    while hasattr(inferred, "_proxied"):
        inferred = inferred._proxied
    return inferred


def _infer_generator_return(func, context):
    """Infer the value a generator function returns when it is exhausted.

    This is the value ``yield from`` and ``await`` (through ``__await__``)
    evaluate to for a generator.
    """
    returns = list(func._get_return_nodes_skip_functions())
    if not returns:
        yield nodes.Const(None)
        return
    for return_node in returns:
        if return_node.value is None:
            yield nodes.Const(None)
        else:
            try:
                yield from return_node.value.infer(context=context)
            except InferenceError:
                yield util.Uninferable


def _has_unknown_bases(instance):
    """Whether the instance's class may inherit from an unknown base.

    Every class with fully known bases has ``builtins.object`` among its
    ancestors; an unknown base breaks that chain, so ``__await__`` may be
    inherited from a base that cannot be seen.
    """
    cls = instance._proxied
    if cls.qname() == "builtins.object":
        return False
    return all(ancestor.qname() != "builtins.object" for ancestor in cls.ancestors())


def _infer_awaitable_instance(self, inferred, context):
    """Infer the result of awaiting an instance.

    Instances without ``__await__`` are yielded unchanged: calling an
    ``async def`` function already infers as its return value, so a name
    bound to such a call holds the awaited result rather than a coroutine.
    The exception is an instance whose ``__await__`` may be inherited from
    an unknown base, where the result is uninferable.
    """
    try:
        await_method = next(inferred.igetattr("__await__", context=context))
    except (InferenceError, AttributeInferenceError, StopIteration):
        if _has_unknown_bases(inferred):
            yield util.Uninferable
        else:
            yield inferred
        return
    if not isinstance(await_method, bases.BoundMethod):
        yield util.Uninferable
        return
    for result in await_method.infer_call_result(self, context):
        if isinstance(result, bases.Generator) and not isinstance(
            result, bases.AsyncGenerator
        ):
            yield from _infer_generator_return(result.parent, context)
        else:
            # ``__await__`` must return an iterator; only a generator's
            # return value (the ``StopIteration`` value) is known statically.
            yield util.Uninferable


def _is_async_call(node, context):
    """Whether the node is a call to an ``async def`` function.

    Such a call already infers as the value the function returns, even
    when that value is itself an awaitable instance, so awaiting it must
    not unwrap the value through ``__await__`` a second time. The callee
    is inferred in a cloned context so the call itself can still be
    inferred afterwards.
    """
    if not isinstance(node, nodes.Call):
        return False
    callees = list(node.func.infer(context=copy_context(context)))
    return bool(callees) and all(
        isinstance(_unwrap_method(callee), nodes.AsyncFunctionDef)
        and not _unwrap_method(callee).is_generator()
        for callee in callees
    )


def _name_assigned_values(name_node, context):
    """Return the values assigned to a name, or None if not statically known."""
    _, assignments = name_node.lookup(name_node.name)
    values = []
    for assignment in assignments:
        assigned_stmts = getattr(assignment, "assigned_stmts", None)
        if assigned_stmts is None:
            return None
        try:
            values.extend(assigned_stmts(context=context))
        except InferenceError:
            return None
    if not values or any(not isinstance(value, nodes.NodeNG) for value in values):
        return None
    return values


def _infer_awaited_value(self, value, context, seen_names):
    """Infer the result of awaiting the given value node.

    A name is awaited through each of its assigned values, so a coroutine
    stored in a variable is treated like the call that produced it rather
    than being unwrapped through ``__await__`` a second time.
    """
    if isinstance(value, nodes.Name) and id(value) not in seen_names:
        assigned_values = _name_assigned_values(value, context)
        if assigned_values is not None:
            seen_names = seen_names | {id(value)}
            for assigned_value in assigned_values:
                try:
                    yield from _infer_awaited_value(
                        self, assigned_value, context, seen_names
                    )
                except InferenceError:
                    yield util.Uninferable
            return
    if isinstance(value, nodes.IfExp):
        yield from _infer_awaited_value(self, value.body, context, seen_names)
        yield from _infer_awaited_value(self, value.orelse, context, seen_names)
        return
    if _is_async_call(value, context):
        yield from value.infer(context=context)
        return
    for inferred in value.infer(context=context):
        if isinstance(inferred, util.UninferableBase):
            yield inferred
        elif isinstance(inferred, bases.AsyncGenerator):
            # An async generator is not awaitable.
            yield util.Uninferable
        elif isinstance(inferred, bases.Generator):
            # A generator-based coroutine, e.g. decorated with
            # ``types.coroutine``.
            yield from _infer_generator_return(inferred.parent, context)
        elif isinstance(inferred, bases.Instance):
            yield from _infer_awaitable_instance(self, inferred, context)
        else:
            yield inferred


@decorators.raise_if_nothing_inferred
@decorators.path_wrapper
def await_infer(self, context=None):
    """Infer an ``await`` expression.

    Calling an ``async def`` function infers as the value it returns, so
    ``await`` on such a call, or on a name bound to one, yields that same
    value. Awaiting an instance with ``__await__`` yields the return
    value of the iterator it returns.
    """
    yield from _infer_awaited_value(self, self.value, context, frozenset())
    return {"node": self, "context": context}


def _infer_context_manager(self, mgr, context):
    try:
        inferred = next(mgr.infer(context=context))
    except StopIteration as e:
        raise InferenceError(node=mgr) from e
    is_async = isinstance(self, nodes.AsyncWith)
    if isinstance(inferred, bases.Generator):
        # Check if it is decorated with contextlib.contextmanager, or with
        # contextlib.asynccontextmanager for ``async with``.
        expected_decorator = _CONTEXTLIB_ASYNC_MGR if is_async else _CONTEXTLIB_MGR
        func = inferred.parent
        if not func.decorators:
            raise InferenceError(
                "No decorators found on inferred generator %s", node=func
            )

        for decorator_node in func.decorators.nodes:
            decorator = next(decorator_node.infer(context=context), None)
            if isinstance(decorator, nodes.FunctionDef):
                if decorator.qname() == expected_decorator:
                    break
        else:
            # It doesn't interest us.
            raise InferenceError(node=func)
        try:
            yield next(inferred.infer_yield_types())
        except StopIteration as e:
            raise InferenceError(node=func) from e

    elif isinstance(inferred, bases.Instance):
        enter_name = "__aenter__" if is_async else "__enter__"
        try:
            enter = next(inferred.igetattr(enter_name, context=context))
        except (InferenceError, AttributeInferenceError, StopIteration) as exc:
            raise InferenceError(node=inferred) from exc
        if not isinstance(enter, bases.BoundMethod):
            raise InferenceError(node=enter)
        yield from enter.infer_call_result(self, context)
    else:
        raise InferenceError(node=mgr)


@decorators.raise_if_nothing_inferred
def with_assigned_stmts(
    self: nodes.With,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    """Infer names and other nodes from a *with* statement.

    This enables only inference for name binding in a *with* statement.
    For instance, in the following code, inferring `func` will return
    the `ContextManager` class, not whatever ``__enter__`` returns.
    We are doing this intentionally, because we consider that the context
    manager result is whatever __enter__ returns and what it is binded
    using the ``as`` keyword.

        class ContextManager(object):
            def __enter__(self):
                return 42
        with ContextManager() as f:
            pass

        # ContextManager().infer() will return ContextManager
        # f.infer() will return 42.

    Arguments:
        self: nodes.With
        node: The target of the assignment, `as (a, b)` in `with foo as (a, b)`.
        context: Inference context used for caching already inferred objects
        assign_path:
            A list of indices, where each index specifies what item to fetch from
            the inference results.
    """
    try:
        mgr = next(mgr for (mgr, vars) in self.items if vars == node)
    except StopIteration:
        return None
    if assign_path is None:
        yield from _infer_context_manager(self, mgr, context)
    else:
        for result in _infer_context_manager(self, mgr, context):
            # Walk the assign_path and get the item at the final index.
            obj = result
            for index in assign_path:
                if not hasattr(obj, "elts"):
                    raise InferenceError(
                        "Wrong type ({targets!r}) for {node!r} assignment",
                        node=self,
                        targets=node,
                        assign_path=assign_path,
                        context=context,
                    )
                try:
                    obj = obj.elts[index]
                except IndexError as exc:
                    raise InferenceError(
                        "Tried to infer a nonexistent target with index {index} "
                        "in {node!r}.",
                        node=self,
                        targets=node,
                        assign_path=assign_path,
                        context=context,
                    ) from exc
                except TypeError as exc:
                    raise InferenceError(
                        "Tried to unpack a non-iterable value in {node!r}.",
                        node=self,
                        targets=node,
                        assign_path=assign_path,
                        context=context,
                    ) from exc
            yield obj
    return {
        "node": self,
        "unknown": node,
        "assign_path": assign_path,
        "context": context,
    }


@decorators.raise_if_nothing_inferred
def named_expr_assigned_stmts(
    self: nodes.NamedExpr,
    node: node_classes.AssignedStmtsPossibleNode,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    """Infer names and other nodes from an assignment expression."""
    if self.target == node:
        yield from self.value.infer(context=context)
    else:
        raise InferenceError(
            "Cannot infer NamedExpr node {node!r}",
            node=self,
            assign_path=assign_path,
            context=context,
        )


@decorators.yes_if_nothing_inferred
def starred_assigned_stmts(  # noqa: C901
    self: nodes.Starred,
    node: node_classes.AssignedStmtsPossibleNode = None,
    context: InferenceContext | None = None,
    assign_path: list[int] | None = None,
) -> Any:
    """
    Arguments:
        self: nodes.Starred
        node: a node related to the current underlying Node.
        context: Inference context used for caching already inferred objects
        assign_path:
            A list of indices, where each index specifies what item to fetch from
            the inference results.
    """

    # pylint: disable = too-many-locals, too-many-statements, too-many-branches

    def _determine_starred_iteration_lookups(
        starred: nodes.Starred, target: nodes.Tuple, lookups: list[tuple[int, int]]
    ) -> None:
        # Determine the lookups for the rhs of the iteration
        itered = target.itered()
        for index, element in enumerate(itered):
            if isinstance(element, nodes.Starred) and element is starred:
                lookups.append((index, len(itered)))
                break
            if isinstance(element, nodes.Tuple):
                lookups.append((index, len(element.itered())))
                _determine_starred_iteration_lookups(starred, element, lookups)

    stmt = self.statement()
    if not isinstance(stmt, (nodes.Assign, nodes.For)):
        raise InferenceError(
            "Statement {stmt!r} enclosing {node!r} must be an Assign or For node.",
            node=self,
            stmt=stmt,
            unknown=node,
            context=context,
        )

    if context is None:
        context = InferenceContext()

    if isinstance(stmt, nodes.Assign):
        value = stmt.value
        lhs = stmt.targets[0]
        if not isinstance(lhs, nodes.BaseContainer):
            yield util.Uninferable
            return

        if sum(1 for _ in lhs.nodes_of_class(nodes.Starred)) > 1:
            raise InferenceError(
                "Too many starred arguments in the assignment targets {lhs!r}.",
                node=self,
                targets=lhs,
                unknown=node,
                context=context,
            )

        try:
            rhs = next(value.infer(context))
        except (InferenceError, StopIteration):
            yield util.Uninferable
            return
        if isinstance(rhs, util.UninferableBase) or not hasattr(rhs, "itered"):
            yield util.Uninferable
            return

        try:
            elts = collections.deque(rhs.itered())  # type: ignore[union-attr]
        except TypeError:
            yield util.Uninferable
            return

        # Unpack iteratively the values from the rhs of the assignment,
        # until the find the starred node. What will remain will
        # be the list of values which the Starred node will represent
        # This is done in two steps, from left to right to remove
        # anything before the starred node and from right to left
        # to remove anything after the starred node.

        for index, left_node in enumerate(lhs.elts):
            if not isinstance(left_node, nodes.Starred):
                if not elts:
                    break
                elts.popleft()
                continue
            lhs_elts = collections.deque(reversed(lhs.elts[index:]))
            for right_node in lhs_elts:
                if not isinstance(right_node, nodes.Starred):
                    if not elts:
                        break
                    elts.pop()
                    continue

                # We're done unpacking.
                packed = nodes.List(
                    ctx=Context.Store,
                    parent=self,
                    lineno=lhs.lineno,
                    col_offset=lhs.col_offset,
                )
                packed.postinit(elts=list(elts))
                yield packed
                break

    if isinstance(stmt, nodes.For):
        try:
            inferred_iterable = next(stmt.iter.infer(context=context))
        except (InferenceError, StopIteration):
            yield util.Uninferable
            return
        if isinstance(inferred_iterable, util.UninferableBase) or not hasattr(
            inferred_iterable, "itered"
        ):
            yield util.Uninferable
            return
        try:
            itered = inferred_iterable.itered()  # type: ignore[union-attr]
        except TypeError:
            yield util.Uninferable
            return

        target = stmt.target

        if not isinstance(target, nodes.Tuple):
            raise InferenceError(
                f"Could not make sense of this, the target must be a tuple, not {type(target)!r}",
                context=context,
            )

        lookups: list[tuple[int, int]] = []
        _determine_starred_iteration_lookups(self, target, lookups)
        if not lookups:
            raise InferenceError(
                "Could not make sense of this, needs at least a lookup", context=context
            )

        # Make the last lookup a slice, since that what we want for a Starred node
        last_element_index, last_element_length = lookups[-1]
        is_starred_last = last_element_index == (last_element_length - 1)

        # The elements after the starred one are counted back from the end of the
        # iterable, whose length is unrelated to the target's.
        lookup_slice = slice(
            last_element_index,
            (
                None
                if is_starred_last
                else -(last_element_length - last_element_index - 1)
            ),
        )
        last_lookup = lookup_slice

        for element in itered:
            # We probably want to infer the potential values *for each* element in an
            # iterable, but we can't infer a list of all values, when only a list of
            # step values are expected:
            #
            # for a, *b in [...]:
            #   b
            #
            # *b* should now point to just the elements at that particular iteration step,
            # which astroid can't know about.

            found_element = None
            for index, lookup in enumerate(lookups):
                if not hasattr(element, "itered"):
                    break
                if index + 1 is len(lookups):
                    cur_lookup: slice | int = last_lookup
                else:
                    # Grab just the index, not the whole length
                    cur_lookup = lookup[0]
                try:
                    itered_inner_element = element.itered()
                    element = itered_inner_element[cur_lookup]
                except IndexError:
                    break
                except TypeError:
                    # Most likely the itered() call failed, cannot make sense of this
                    yield util.Uninferable
                    return
                else:
                    found_element = element

            # Only a lookup chain applied to completion ends with the slice
            # lookup, which extracts a list. Breaking out of the loop early
            # leaves the last intermediate element instead (or nothing, when
            # the first lookup fails), which says nothing about the starred
            # values.
            if not isinstance(found_element, list):
                yield util.Uninferable
                return

            unpacked = nodes.List(
                ctx=Context.Store,
                parent=self,
                lineno=self.lineno,
                col_offset=self.col_offset,
            )
            unpacked.postinit(elts=found_element)
            yield unpacked
            return

        yield util.Uninferable


@decorators.yes_if_nothing_inferred
def match_mapping_assigned_stmts(
    self: nodes.MatchMapping,
    node: nodes.AssignName,
    context: InferenceContext | None = None,
    assign_path: None = None,
) -> Generator[nodes.NodeNG]:
    """Return empty generator (return -> raises StopIteration) so inferred value
    is Uninferable.
    """
    return
    yield


@decorators.yes_if_nothing_inferred
def match_star_assigned_stmts(
    self: nodes.MatchStar,
    node: nodes.AssignName,
    context: InferenceContext | None = None,
    assign_path: None = None,
) -> Generator[nodes.NodeNG]:
    """Return empty generator (return -> raises StopIteration) so inferred value
    is Uninferable.
    """
    return
    yield


@decorators.yes_if_nothing_inferred
def match_as_assigned_stmts(
    self: nodes.MatchAs,
    node: nodes.AssignName,
    context: InferenceContext | None = None,
    assign_path: None = None,
) -> Generator[nodes.NodeNG]:
    """Infer MatchAs as the Match subject if it's the only MatchCase pattern
    else raise StopIteration to yield Uninferable.
    """
    if (
        isinstance(self.parent, nodes.MatchCase)
        and isinstance(self.parent.parent, nodes.Match)
        and self.pattern is None
    ):
        yield self.parent.parent.subject


@decorators.yes_if_nothing_inferred
def generic_type_assigned_stmts(
    self: nodes.TypeVar | nodes.TypeVarTuple | nodes.ParamSpec,
    node: nodes.AssignName,
    context: InferenceContext | None = None,
    assign_path: None = None,
) -> Generator[nodes.NodeNG]:
    """Return the type parameter node itself so inference doesn't fail
    when evaluating __class_getitem__ and so that the node's type is
    preserved for downstream checks (e.g. TypeVarTuple starred handling).
    """
    yield self
