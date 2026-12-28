# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""
Inference objects are a way to represent composite AST nodes,
which are used only as inference results, so they can't be found in the
original AST tree. For instance, inferring the following frozenset use,
leads to an inferred FrozenSet:

    Call(func=Name('frozenset'), args=Tuple(...))
"""

from __future__ import annotations

from collections.abc import Generator, Iterator
from functools import cached_property
from typing import Literal, NoReturn, Self

from astroid import bases, util
from astroid.context import InferenceContext, copy_context
from astroid.exceptions import (
    AttributeInferenceError,
    InferenceError,
    MroError,
    SuperError,
)
from astroid.interpreter import objectmodel
from astroid.manager import AstroidManager
from astroid.nodes import node_classes, scoped_nodes
from astroid.typing import InferenceResult, SuccessfulInferenceResult


class FrozenSet(node_classes.BaseContainer):
    """Class representing a FrozenSet composite node."""

    def pytype(self) -> Literal["builtins.frozenset"]:
        return "builtins.frozenset"

    def _infer(self, context: InferenceContext | None = None):
        yield self

    @cached_property
    def _proxied(self):
        ast_builtins = AstroidManager().builtins_module
        return ast_builtins.getattr("frozenset")[0]


class Super(node_classes.NodeNG):
    """Proxy class over a super call.

    This class offers almost the same behaviour as Python's super,
    which is MRO lookups for retrieving attributes from the parents.

    The *mro_pointer* is the place in the MRO from where we should
    start looking, not counting it. *mro_type* is the object which
    provides the MRO, it can be both a type or an instance.
    *self_class* is the class where the super call is, while
    *scope* is the function where the super call is.
    """

    special_attributes = objectmodel.SuperModel()

    def __init__(
        self,
        mro_pointer: SuccessfulInferenceResult,
        mro_type: SuccessfulInferenceResult,
        self_class: scoped_nodes.ClassDef,
        scope: scoped_nodes.FunctionDef,
        call: node_classes.Call,
    ) -> None:
        self.type = mro_type
        self.mro_pointer = mro_pointer
        self._class_based = False
        self._self_class = self_class
        self._scope = scope
        super().__init__(
            parent=scope,
            lineno=scope.lineno,
            col_offset=scope.col_offset,
            end_lineno=scope.end_lineno,
            end_col_offset=scope.end_col_offset,
        )

    def _infer(self, context: InferenceContext | None = None):
        yield self

    def super_mro(self):
        """Get the MRO which will be used to lookup attributes in this super."""
        if not isinstance(self.mro_pointer, scoped_nodes.ClassDef):
            raise SuperError(
                "The first argument to super must be a subtype of "
                "type, not {mro_pointer}.",
                super_=self,
            )

        if isinstance(self.type, scoped_nodes.ClassDef):
            # `super(type, type)`, most likely in a class method.
            self._class_based = True
            mro_type = self.type
        else:
            mro_type = getattr(self.type, "_proxied", None)
            if not isinstance(mro_type, (bases.Instance, scoped_nodes.ClassDef)):
                raise SuperError(
                    "The second argument to super must be an "
                    "instance or subtype of type, not {type}.",
                    super_=self,
                )

        mro = mro_type.mro()
        if self.mro_pointer not in mro:
            raise SuperError(
                "The second argument to super must be an "
                "instance or subtype of type, not {type}.",
                super_=self,
            )

        index = mro.index(self.mro_pointer)
        return mro[index + 1 :]

    @cached_property
    def _proxied(self):
        ast_builtins = AstroidManager().builtins_module
        return ast_builtins.getattr("super")[0]

    def pytype(self) -> Literal["builtins.super"]:
        return "builtins.super"

    def display_type(self) -> str:
        return "Super of"

    @property
    def name(self):
        """Get the name of the MRO pointer."""
        return self.mro_pointer.name

    def qname(self) -> Literal["super"]:
        return "super"

    def igetattr(  # noqa: C901
        self, name: str, context: InferenceContext | None = None
    ) -> Iterator[InferenceResult]:
        """Retrieve the inferred values of the given attribute name."""
        # '__class__' is a special attribute that should be taken directly
        # from the special attributes dict
        if name == "__class__":
            yield self.special_attributes.lookup(name)
            return

        try:
            mro = self.super_mro()
        # Don't let invalid MROs or invalid super calls
        # leak out as is from this function.
        except SuperError as exc:
            raise AttributeInferenceError(
                (
                    "Lookup for {name} on {target!r} because super call {super!r} "
                    "is invalid."
                ),
                target=self,
                attribute=name,
                context=context,
                super_=exc.super_,
            ) from exc
        except MroError as exc:
            raise AttributeInferenceError(
                (
                    "Lookup for {name} on {target!r} failed because {cls!r} has an "
                    "invalid MRO."
                ),
                target=self,
                attribute=name,
                context=context,
                mros=exc.mros,
                cls=exc.cls,
            ) from exc
        found = False
        for cls in mro:
            if name not in cls.locals:
                continue

            found = True
            for inferred in bases._infer_stmts([cls[name]], context, frame=self):
                if not isinstance(inferred, scoped_nodes.FunctionDef):
                    yield inferred
                    continue

                # We can obtain different descriptors from a super depending
                # on what we are accessing and where the super call is.
                if inferred.type == "classmethod":
                    # Pass original caller for classmethod too
                    yield bases.BoundMethod(inferred, cls, original_caller=self.type)
                elif self._scope.type == "classmethod" and inferred.type == "method":
                    yield inferred
                elif self._class_based or inferred.type == "staticmethod":
                    yield inferred
                elif isinstance(inferred, Property):
                    function = inferred.function
                    try:
                        yield from function.infer_call_result(
                            caller=self, context=context
                        )
                    except InferenceError:
                        yield util.Uninferable
                elif bases._is_property(inferred):
                    # TODO: support other descriptors as well.
                    try:
                        yield from inferred.infer_call_result(self, context)
                    except InferenceError:
                        yield util.Uninferable
                else:
                    # Pass original caller (self.type) so infer_call_result can
                    # correctly resolve Self return types to the actual caller type
                    yield bases.BoundMethod(inferred, cls, original_caller=self.type)

        # Only if we haven't found any explicit overwrites for the
        # attribute we look it up in the special attributes
        if not found and name in self.special_attributes:
            special_attr = self.special_attributes.lookup(name)
            if not isinstance(special_attr, node_classes.Unknown):
                yield special_attr
                return

        if not found:
            raise AttributeInferenceError(target=self, attribute=name, context=context)

    def getattr(self, name, context: InferenceContext | None = None):
        return list(self.igetattr(name, context=context))


class ExceptionInstance(bases.Instance):
    """Class for instances of exceptions.

    It has special treatment for some of the exceptions's attributes,
    which are transformed at runtime into certain concrete objects, such as
    the case of .args.
    """

    @cached_property
    def special_attributes(self):
        qname = self.qname()
        instance = objectmodel.BUILTIN_EXCEPTIONS.get(
            qname, objectmodel.ExceptionInstanceModel
        )
        return instance()(self)


class DictInstance(bases.Instance):
    """Special kind of instances for dictionaries.

    This instance knows the underlying object model of the dictionaries, which means
    that methods such as .values or .items can be properly inferred.
    """

    special_attributes = objectmodel.DictModel()


def _rebind_context(
    saved: InferenceContext, active: InferenceContext | None
) -> InferenceContext:
    """Clone *saved* and its ``extra_context`` with *active* or fresh budget/path."""
    nodes_inferred = active._nodes_inferred if active is not None else [0]
    base_path = active.path if active is not None else set()
    memo: dict[int, InferenceContext] = {}

    def _clone(ctx: InferenceContext) -> InferenceContext:
        ctx_id = id(ctx)
        if ctx_id in memo:
            return memo[ctx_id]
        cloned = ctx.clone()
        memo[ctx_id] = cloned
        cloned._nodes_inferred = nodes_inferred
        cloned.path = base_path.copy()
        cloned.extra_context = {
            node: _clone(extra) for node, extra in ctx.extra_context.items()
        }
        return cloned

    return _clone(saved)


class NamedTupleInstance(bases.Instance):
    """Instance of a namedtuple carrying the bound element nodes."""

    def __init__(
        self,
        proxied: scoped_nodes.ClassDef,
        elts: list[InferenceResult],
        call_context: InferenceContext | None = None,
        default_indices: frozenset[int] = frozenset(),
    ) -> None:
        super().__init__(proxied)
        self._elts = elts
        self._call_context = (
            _rebind_context(call_context, None) if call_context is not None else None
        )
        self._default_indices = default_indices

    def _resolve_elt(
        self, index: int, context: InferenceContext | None
    ) -> InferenceResult:
        elt = self._elts[index]
        if self._call_context is not None and index not in self._default_indices:
            resolved_ctx = _rebind_context(self._call_context, context)
            inferred = util.safe_infer(elt, resolved_ctx)
            return inferred if inferred is not None else util.Uninferable
        return elt

    def getitem(
        self,
        index: SuccessfulInferenceResult,
        context: InferenceContext | None = None,
    ) -> InferenceResult:
        tuple_node = node_classes.Tuple(parent=self._proxied)
        selected = node_classes._container_getitem(
            tuple_node, list(range(len(self._elts))), index, context=context
        )
        if isinstance(selected, node_classes.Tuple):
            elt_indices: list[int] = selected.elts  # type: ignore[assignment]
            resolved = [self._resolve_elt(i, context) for i in elt_indices]
            selected.postinit(elts=resolved)  # type: ignore[arg-type]
            return selected
        return self._resolve_elt(selected, context)


def _infer_or_uninferable(
    context: InferenceContext | None, node: node_classes.NodeNG
) -> InferenceResult:
    """Infer *node* in a copy of *context*, or ``Uninferable`` if ambiguous."""
    inferred = util.safe_infer(node, copy_context(context))
    return inferred if inferred is not None else util.Uninferable


class TemplateStrInstance(bases.Instance):
    """Instance of ``string.templatelib.Template`` (a t-string result).

    It carries the originating :class:`TemplateStr` node so that the
    ``strings``, ``values`` and ``interpolations`` members can be inferred
    from the actual template contents, mirroring PEP 750 runtime semantics.
    The inference context the t-string was inferred in is kept too, so that
    the interpolated expressions resolve the same way (e.g. function arguments
    bound by a call).
    """

    special_attributes = objectmodel.TemplateStrModel()

    def __init__(
        self,
        proxied: scoped_nodes.ClassDef,
        node: node_classes.TemplateStr,
        context: InferenceContext | None = None,
    ) -> None:
        super().__init__(proxied)
        self._node = node
        self._context = context.clone() if context is not None else None

    def _tuple(self, elts: list[InferenceResult]) -> node_classes.Tuple:
        tuple_node = node_classes.Tuple(parent=self._node)
        tuple_node.postinit(elts=elts)  # type: ignore[arg-type]
        return tuple_node

    def _interpolations(self) -> list[node_classes.Interpolation]:
        return [
            value
            for value in self._node.values
            if isinstance(value, node_classes.Interpolation)
        ]

    def template_strings(self) -> node_classes.Tuple:
        # ``strings`` is the constant segments around each interpolation, with
        # an empty string inserted wherever interpolations are adjacent or at
        # an edge, so that ``len(strings) == len(interpolations) + 1``.
        strings: list[str] = []
        buffer = ""
        for value in self._node.values:
            if isinstance(value, node_classes.Interpolation):
                strings.append(buffer)
                buffer = ""
            else:
                # The parser only puts constant segments between interpolations.
                assert isinstance(value, node_classes.Const)
                buffer += str(value.value)
        strings.append(buffer)
        return self._tuple([node_classes.Const(string) for string in strings])

    def template_interpolations(self) -> node_classes.Tuple:
        return self._tuple(
            [
                _infer_or_uninferable(self._context, value)
                for value in self._interpolations()
            ]
        )

    def template_values(self) -> node_classes.Tuple:
        return self._tuple(
            [
                _infer_or_uninferable(self._context, value.value)
                for value in self._interpolations()
            ]
        )

    def infer_binary_op(
        self,
        opnode: node_classes.AugAssign | node_classes.BinOp,
        operator: str,
        other: InferenceResult,
        context: InferenceContext,
        method: SuccessfulInferenceResult,
    ) -> Generator[InferenceResult]:
        # ``Template + Template`` concatenates both templates. Anything else
        # (e.g. ``Template + str``) raises ``TypeError`` at runtime. The
        # reflected ``__radd__`` is never reached with two templates, since
        # ``__add__`` already succeeds on the left one.
        if operator == "+" and isinstance(other, TemplateStrInstance):
            concatenated = node_classes.TemplateStr(
                lineno=opnode.lineno,
                col_offset=opnode.col_offset,
                parent=opnode,
                end_lineno=opnode.end_lineno,
                end_col_offset=opnode.end_col_offset,
            )
            concatenated.postinit(values=[*self._node.values, *other._node.values])
            yield TemplateStrInstance(self._proxied, concatenated, context)
            return
        yield util.Uninferable


class InterpolationInstance(bases.Instance):
    """Instance of ``string.templatelib.Interpolation``.

    It carries the originating :class:`Interpolation` node so that ``value``,
    ``expression``, ``conversion`` and ``format_spec`` can be inferred.
    """

    special_attributes = objectmodel.InterpolationModel()

    def __init__(
        self,
        proxied: scoped_nodes.ClassDef,
        node: node_classes.Interpolation,
        context: InferenceContext | None = None,
    ) -> None:
        super().__init__(proxied)
        self._node = node
        self._context = context.clone() if context is not None else None

    def interpolation_value(self) -> InferenceResult:
        return _infer_or_uninferable(self._context, self._node.value)

    def interpolation_expression(self) -> node_classes.Const:
        return node_classes.Const(self._node.str)

    def interpolation_conversion(self) -> node_classes.Const:
        # ``conversion`` is ``None`` at runtime when no ``!r``/``!s``/``!a`` is
        # used (the AST stores ``-1``), otherwise the conversion character.
        conversion = self._node.conversion
        if conversion == -1:
            return node_classes.Const(None)
        return node_classes.Const(chr(conversion))

    def interpolation_format_spec(self) -> InferenceResult:
        # ``format_spec`` is an empty string at runtime when absent, otherwise
        # the rendered spec (itself a JoinedStr that infers to a ``str``).
        if self._node.format_spec is None:
            return node_classes.Const("")
        return _infer_or_uninferable(self._context, self._node.format_spec)


# Custom objects tailored for dictionary views
# returned by dict.items(), dict.keys() and dict.values().
class DictItems(bases.Proxy):
    __str__ = node_classes.NodeNG.__str__
    __repr__ = node_classes.NodeNG.__repr__


class DictKeys(bases.Proxy):
    __str__ = node_classes.NodeNG.__str__
    __repr__ = node_classes.NodeNG.__repr__


class DictValues(bases.Proxy):
    __str__ = node_classes.NodeNG.__str__
    __repr__ = node_classes.NodeNG.__repr__


class PartialFunction(scoped_nodes.FunctionDef):
    """A class representing partial function obtained via functools.partial."""

    def __init__(
        self,
        call=None,
        name=None,
        lineno=None,
        col_offset=None,
        parent=None,
        *,
        end_lineno=None,
        end_col_offset=None,
        filled_args=None,
        filled_keywords=None,
    ):
        super().__init__(
            name,
            lineno=lineno,
            col_offset=col_offset,
            end_col_offset=end_col_offset,
            end_lineno=end_lineno,
            parent=parent,
        )
        if call is None:
            self.filled_args = list(filled_args or [])
            self.filled_keywords = dict(filled_keywords or {})
        else:
            self.filled_args = call.positional_arguments[1:]
            self.filled_keywords = call.keyword_arguments

            wrapped_function = call.positional_arguments[0]
            inferred_wrapped_function = next(wrapped_function.infer())
            if isinstance(inferred_wrapped_function, PartialFunction):
                self.filled_args = (
                    inferred_wrapped_function.filled_args + self.filled_args
                )
                self.filled_keywords = {
                    **inferred_wrapped_function.filled_keywords,
                    **self.filled_keywords,
                }

        self.filled_positionals = len(self.filled_args)

    def implicit_parameters(self) -> Literal[0]:
        # The partial object is never bound by itself: no implicit argument.
        return 0

    def infer_call_result(
        self,
        caller: SuccessfulInferenceResult | None,
        context: InferenceContext | None = None,
    ) -> Iterator[InferenceResult]:
        if context:
            assert (
                context.callcontext
            ), "CallContext should be set before inferring call result"
            current_passed_keywords = {
                keyword for (keyword, _) in context.callcontext.keywords
            }
            for keyword, value in self.filled_keywords.items():
                if keyword not in current_passed_keywords:
                    context.callcontext.keywords.append((keyword, value))

            call_context_args = context.callcontext.args or []
            context.callcontext.args = self.filled_args + call_context_args

        return super().infer_call_result(caller=caller, context=context)

    def qname(self) -> str:
        return self.__class__.__name__


# TODO: Hack to solve the circular import problem between node_classes and objects
# This is not needed in 2.0, which has a cleaner design overall
node_classes.Dict.__bases__ = (node_classes.NodeNG, DictInstance)


class Property(scoped_nodes.FunctionDef):
    """Class representing a Python property."""

    def __init__(self, function, name=None, lineno=None, col_offset=None, parent=None):
        self.function = function
        super().__init__(
            name,
            lineno=lineno,
            col_offset=col_offset,
            parent=parent,
            end_col_offset=function.end_col_offset,
            end_lineno=function.end_lineno,
        )

    special_attributes = objectmodel.PropertyModel()
    type = "property"

    def pytype(self) -> Literal["builtins.property"]:
        return "builtins.property"

    def callable(self) -> Literal[False]:
        return False

    def infer_call_result(
        self,
        caller: SuccessfulInferenceResult | None,
        context: InferenceContext | None = None,
    ) -> NoReturn:
        raise InferenceError("Properties are not callable")

    def _infer(self, context: InferenceContext | None = None) -> Generator[Self]:
        yield self
