# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

"""Astroid hooks for various builtins."""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable, Iterable, Iterator
from functools import lru_cache, partial
from typing import NoReturn, cast

from astroid import arguments, helpers, nodes, objects, util
from astroid.bases import Instance
from astroid.builder import AstroidBuilder
from astroid.context import InferenceContext
from astroid.exceptions import (
    AstroidTypeError,
    AttributeInferenceError,
    InferenceError,
    MroError,
    UseInferenceDefault,
)
from astroid.inference_tip import inference_tip
from astroid.manager import AstroidManager
from astroid.nodes import scoped_nodes
from astroid.typing import (
    ConstFactoryResult,
    InferenceResult,
    SuccessfulInferenceResult,
)

ContainerObjects = (
    objects.FrozenSet | objects.DictItems | objects.DictKeys | objects.DictValues
)

BuiltContainers = type[tuple] | type[list] | type[set] | type[frozenset]

CopyResult = nodes.Dict | nodes.List | nodes.Set | objects.FrozenSet

OBJECT_DUNDER_NEW = "object.__new__"

# Largest field width/precision we are willing to materialize when inferring a
# str.format() call. A crafted template such as "{:>2000000000}" would otherwise
# eagerly build a multi-gigabyte string during inference.
_MAX_FORMAT_FIELD_SIZE = int(1e8)

# Largest str/bytes constant we are willing to expand into one node per
# character when inferring container calls and dict.fromkeys.
_MAX_INFERABLE_STR_LEN = int(1e8)


@lru_cache(maxsize=1)
def _get_bounded_formatter():
    """Build the formatter lazily: importing ``string`` is costly at import time."""
    import string  # pylint: disable=import-outside-toplevel

    class _BoundedFormatter(string.Formatter):
        """A ``str.format`` implementation that refuses oversized width/precision.

        The only multi-digit numbers in a format spec are the width and the
        precision, so bailing when any digit run exceeds the limit covers both.
        Nested replacement fields ("{:>{}}") are already resolved by ``Formatter``
        before ``format_field`` runs, so this also catches sizes passed as
        arguments.
        """

        def format_field(self, value: object, format_spec: str) -> str:
            for size in re.findall(r"\d+", format_spec):
                if int(size) > _MAX_FORMAT_FIELD_SIZE:
                    raise ValueError("format field size exceeds inference limit")
            return cast(str, super().format_field(value, format_spec))

    return _BoundedFormatter()


STR_CLASS = """
class whatever(object):
    def join(self, iterable):
        return {rvalue}
    def replace(self, old, new, count=None):
        return {rvalue}
    def format(self, *args, **kwargs):
        return {rvalue}
    def encode(self, encoding='ascii', errors=None):
        return b''
    def decode(self, encoding='ascii', errors=None):
        return u''
    def capitalize(self):
        return {rvalue}
    def title(self):
        return {rvalue}
    def lower(self):
        return {rvalue}
    def upper(self):
        return {rvalue}
    def swapcase(self):
        return {rvalue}
    def index(self, sub, start=None, end=None):
        return 0
    def find(self, sub, start=None, end=None):
        return 0
    def count(self, sub, start=None, end=None):
        return 0
    def strip(self, chars=None):
        return {rvalue}
    def lstrip(self, chars=None):
        return {rvalue}
    def rstrip(self, chars=None):
        return {rvalue}
    def rjust(self, width, fillchar=None):
        return {rvalue}
    def center(self, width, fillchar=None):
        return {rvalue}
    def ljust(self, width, fillchar=None):
        return {rvalue}
"""


BYTES_CLASS = """
class whatever(object):
    def join(self, iterable):
        return {rvalue}
    def replace(self, old, new, count=None):
        return {rvalue}
    def decode(self, encoding='ascii', errors=None):
        return u''
    def capitalize(self):
        return {rvalue}
    def title(self):
        return {rvalue}
    def lower(self):
        return {rvalue}
    def upper(self):
        return {rvalue}
    def swapcase(self):
        return {rvalue}
    def index(self, sub, start=None, end=None):
        return 0
    def find(self, sub, start=None, end=None):
        return 0
    def count(self, sub, start=None, end=None):
        return 0
    def strip(self, chars=None):
        return {rvalue}
    def lstrip(self, chars=None):
        return {rvalue}
    def rstrip(self, chars=None):
        return {rvalue}
    def rjust(self, width, fillchar=None):
        return {rvalue}
    def center(self, width, fillchar=None):
        return {rvalue}
    def ljust(self, width, fillchar=None):
        return {rvalue}
"""


def _use_default() -> NoReturn:  # pragma: no cover
    raise UseInferenceDefault()


def _extend_string_class(class_node, code, rvalue):
    """Function to extend builtin str/unicode class."""
    code = code.format(rvalue=rvalue)
    fake = AstroidBuilder(AstroidManager()).string_build(code)["whatever"]
    for method in fake.mymethods():
        method.parent = class_node
        method.lineno = None
        method.col_offset = None
        if "__class__" in method.locals:
            method.locals["__class__"] = [class_node]
        class_node.locals[method.name] = [method]
        method.parent = class_node


def _extend_builtins(class_transforms):
    builtin_ast = AstroidManager().builtins_module
    for class_name, transform in class_transforms.items():
        transform(builtin_ast[class_name])


def on_bootstrap():
    """Called by astroid_bootstrapping()."""
    _extend_builtins(
        {
            "bytes": partial(_extend_string_class, code=BYTES_CLASS, rvalue="b''"),
            "str": partial(_extend_string_class, code=STR_CLASS, rvalue="''"),
        }
    )


def _builtin_dispatch_predicate(node: nodes.Call) -> bool:
    # pylint: disable = too-many-boolean-expressions
    # This runs on every Call node, so the checks are ordered by cost: each one
    # is a constant-time attribute or type check, except ``node.root()``, which
    # walks up every parent to the module and must stay last.
    if (
        isinstance(node.func, nodes.Name)
        and node.func.name == "type"
        and isinstance(node.parent, nodes.Assign)
        and len(node.parent.targets) == 1
        and isinstance(node.parent.targets[0], nodes.AssignName)
        and node.parent.targets[0].name in {"Pattern", "Match"}
        and node.root().name == "re"
    ):
        # Handle re.Pattern and re.Match in brain_re
        # Match these patterns from stdlib/re.py
        # ```py
        # Pattern = type(...)
        # Match = type(...)
        # ```
        return False
    if isinstance(node.func, nodes.Name):
        return node.func.name in _BUILTIN_INFERENCE_FUNCS
    if isinstance(node.func, nodes.Attribute):
        return (
            node.func.attrname == "fromkeys"
            and isinstance(node.func.expr, nodes.Name)
            and node.func.expr.name == "dict"
        )
    return False


def _builtin_dispatch_transform(
    node: nodes.Call, context: InferenceContext | None = None
) -> Iterator:
    func = node.func
    if isinstance(func, nodes.Name):
        builtin_name = func.name
    else:
        builtin_name = "dict.fromkeys"
    transform = _BUILTIN_INFERENCE_FUNCS[builtin_name]
    result = transform(node, context=context)
    if result:
        if not result.parent:
            # Let the transformation function determine
            # the parent for its result. Otherwise,
            # we set it to be the node we transformed from.
            result.parent = node

        if result.lineno is None:
            result.lineno = node.lineno
        # Can be a 'Module' see https://github.com/pylint-dev/pylint/issues/4671
        # We don't have a regression test on this one: be careful
        if hasattr(result, "col_offset") and result.col_offset is None:
            result.col_offset = node.col_offset
    return iter([result])


def _container_generic_inference(
    node: nodes.Call,
    context: InferenceContext | None,
    node_type: type[nodes.BaseContainer],
    transform: Callable[[SuccessfulInferenceResult], nodes.BaseContainer | None],
) -> nodes.BaseContainer:
    args = node.args
    if not args:
        return node_type(
            lineno=node.lineno,
            col_offset=node.col_offset,
            parent=node.parent,
            end_lineno=node.end_lineno,
            end_col_offset=node.end_col_offset,
        )
    if len(node.args) > 1:
        raise UseInferenceDefault()

    (arg,) = args
    transformed = transform(arg)
    if not transformed:
        try:
            inferred = next(arg.infer(context=context))
        except (InferenceError, StopIteration) as exc:
            raise UseInferenceDefault from exc
        if isinstance(inferred, util.UninferableBase):
            raise UseInferenceDefault
        transformed = transform(inferred)
    if not transformed or isinstance(transformed, util.UninferableBase):
        raise UseInferenceDefault
    return transformed


def _container_generic_transform(
    arg: SuccessfulInferenceResult,
    context: InferenceContext | None,
    klass: type[nodes.BaseContainer],
    iterables: tuple[type[nodes.BaseContainer] | type[ContainerObjects], ...],
    build_elts: BuiltContainers,
) -> nodes.BaseContainer | None:
    elts: Iterable | str | bytes

    if isinstance(arg, klass):
        return arg
    if isinstance(arg, iterables):
        arg = cast((nodes.BaseContainer | ContainerObjects), arg)
        if all(isinstance(elt, nodes.Const) for elt in arg.elts):
            elts = [cast(nodes.Const, elt).value for elt in arg.elts]
        else:
            # TODO: Does not handle deduplication for sets.
            elts = []
            for element in arg.elts:
                if not element:
                    continue
                inferred = util.safe_infer(element, context=context)
                if inferred:
                    evaluated_object = nodes.EvaluatedObject(
                        original=element, value=inferred
                    )
                    elts.append(evaluated_object)
    elif isinstance(arg, nodes.Dict):
        # Dicts need to have consts as strings already.
        elts = [
            item[0].value if isinstance(item[0], nodes.Const) else _use_default()
            for item in arg.items
        ]
    elif isinstance(arg, nodes.Const) and isinstance(arg.value, (str, bytes)):
        # Don't expand an oversized string into one Const node per character.
        if len(arg.value) > _MAX_INFERABLE_STR_LEN:
            return None
        elts = arg.value
    else:
        return None
    return klass.from_elements(elts=build_elts(elts))


def _infer_builtin_container(
    node: nodes.Call,
    context: InferenceContext | None,
    klass: type[nodes.BaseContainer],
    iterables: tuple[type[nodes.NodeNG] | type[ContainerObjects], ...],
    build_elts: BuiltContainers,
) -> nodes.BaseContainer:
    transform_func = partial(
        _container_generic_transform,
        context=context,
        klass=klass,
        iterables=iterables,
        build_elts=build_elts,
    )

    return _container_generic_inference(node, context, klass, transform_func)


# pylint: disable=invalid-name
infer_tuple = partial(
    _infer_builtin_container,
    klass=nodes.Tuple,
    iterables=(
        nodes.List,
        nodes.Set,
        objects.FrozenSet,
        objects.DictItems,
        objects.DictKeys,
        objects.DictValues,
    ),
    build_elts=tuple,
)

infer_list = partial(
    _infer_builtin_container,
    klass=nodes.List,
    iterables=(
        nodes.Tuple,
        nodes.Set,
        objects.FrozenSet,
        objects.DictItems,
        objects.DictKeys,
        objects.DictValues,
    ),
    build_elts=list,
)

infer_set = partial(
    _infer_builtin_container,
    klass=nodes.Set,
    iterables=(nodes.List, nodes.Tuple, objects.FrozenSet, objects.DictKeys),
    build_elts=set,
)

infer_frozenset = partial(
    _infer_builtin_container,
    klass=objects.FrozenSet,
    iterables=(nodes.List, nodes.Tuple, nodes.Set, objects.FrozenSet, objects.DictKeys),
    build_elts=frozenset,
)


def _get_elts(arg, context):
    def is_iterable(n) -> bool:
        return isinstance(n, (nodes.List, nodes.Tuple, nodes.Set))

    try:
        inferred = next(arg.infer(context))
    except (InferenceError, StopIteration) as exc:
        raise UseInferenceDefault from exc
    if isinstance(inferred, nodes.Dict):
        items = inferred.items
    elif is_iterable(inferred):
        items = []
        for elt in inferred.elts:
            # If an item is not a pair of two items,
            # then fallback to the default inference.
            # Also, take in consideration only hashable items,
            # tuples and consts. We are choosing Names as well.
            if not is_iterable(elt):
                raise UseInferenceDefault()
            if len(elt.elts) != 2:
                raise UseInferenceDefault()
            if not isinstance(elt.elts[0], (nodes.Tuple, nodes.Const, nodes.Name)):
                raise UseInferenceDefault()
            items.append(tuple(elt.elts))
    else:
        raise UseInferenceDefault()
    return items


def infer_dict(node: nodes.Call, context: InferenceContext | None = None) -> nodes.Dict:
    """Try to infer a dict call to a Dict node.

    The function treats the following cases:

        * dict()
        * dict(mapping)
        * dict(iterable)
        * dict(iterable, **kwargs)
        * dict(mapping, **kwargs)
        * dict(**kwargs)

    If a case can't be inferred, we'll fallback to default inference.
    """
    call = arguments.CallSite.from_call(node, context=context)
    if call.has_invalid_arguments() or call.has_invalid_keywords():
        raise UseInferenceDefault

    args = call.positional_arguments
    kwargs = list(call.keyword_arguments.items())

    items: list[tuple[InferenceResult, InferenceResult]]
    if not args and not kwargs:
        # dict()
        return nodes.Dict(
            lineno=node.lineno,
            col_offset=node.col_offset,
            parent=node.parent,
            end_lineno=node.end_lineno,
            end_col_offset=node.end_col_offset,
        )
    if kwargs and not args:
        # dict(a=1, b=2, c=4)
        items = [(nodes.Const(key), value) for key, value in kwargs]
    elif len(args) == 1 and kwargs:
        # dict(some_iterable, b=2, c=4)
        elts = _get_elts(args[0], context)
        keys = [(nodes.Const(key), value) for key, value in kwargs]
        items = elts + keys
    elif len(args) == 1:
        items = _get_elts(args[0], context)
    else:
        raise UseInferenceDefault()
    value = nodes.Dict(
        col_offset=node.col_offset,
        lineno=node.lineno,
        parent=node.parent,
        end_lineno=node.end_lineno,
        end_col_offset=node.end_col_offset,
    )
    value.postinit(items)
    return value


def _mro_owner(cls: nodes.ClassDef, context: InferenceContext | None) -> nodes.ClassDef:
    """Return the class whose mro a ``super()`` call with no argument walks.

    ``super()`` with no argument is ``super(__class__, self)``. It starts the
    lookup after the class the method is written in, but it walks the mro of the
    object the method was called on, which can be a subclass, or a class that
    only meets the method's own class in the mro of that subclass (a mixin).
    ``context.boundnode`` is that object when it is known.
    """
    bound = context.boundnode if context is not None else None
    if isinstance(bound, Instance):
        bound_cls = bound._proxied
    elif isinstance(bound, nodes.ClassDef):
        bound_cls = bound
    else:
        return cls
    try:
        if cls in bound_cls.mro():
            return bound_cls
    except MroError:
        pass
    return cls


def infer_super(
    node: nodes.Call, context: InferenceContext | None = None
) -> objects.Super:
    """Understand super calls.

    There are some restrictions for what can be understood:

        * unbounded super (one argument form) is not understood.

        * if the super call is not inside a function (classmethod or method),
          then the default inference will be used.

        * if the super arguments can't be inferred, the default inference
          will be used.
    """
    if len(node.args) == 1:
        # Ignore unbounded super.
        raise UseInferenceDefault

    scope = node.scope()
    if not isinstance(scope, nodes.FunctionDef):
        # Ignore non-method uses of super.
        raise UseInferenceDefault
    if scope.type not in ("classmethod", "method"):
        # Not interested in staticmethods.
        raise UseInferenceDefault

    cls = scoped_nodes.get_wrapping_class(scope)
    if not node.args:
        if cls is None:
            # A ``classmethod`` or ``method`` that is not defined inside a
            # class, e.g. a module level function decorated with
            # ``@classmethod``: there is nothing for the zero argument
            # form to refer to.
            raise UseInferenceDefault
        mro_pointer = cls
        mro_owner = _mro_owner(cls, context)
        # In we are in a classmethod, the interpreter will fill
        # automatically the class as the second argument, not an instance.
        if scope.type == "classmethod":
            mro_type = mro_owner
        else:
            mro_type = mro_owner.instantiate_class()
    else:
        try:
            mro_pointer = next(node.args[0].infer(context=context))
        except (InferenceError, StopIteration) as exc:
            raise UseInferenceDefault from exc
        try:
            mro_type = next(node.args[1].infer(context=context))
        except (InferenceError, StopIteration) as exc:
            raise UseInferenceDefault from exc

    if isinstance(mro_pointer, util.UninferableBase) or isinstance(
        mro_type, util.UninferableBase
    ):
        # No way we could understand this.
        raise UseInferenceDefault

    super_obj = objects.Super(
        mro_pointer=mro_pointer,
        mro_type=mro_type,
        self_class=cls,
        scope=scope,
        call=node,
    )
    super_obj.parent = node
    return super_obj


def _infer_getattr_args(node, context):
    if len(node.args) not in (2, 3):
        # Not a valid getattr call.
        raise UseInferenceDefault

    try:
        obj = next(node.args[0].infer(context=context))
        attr = next(node.args[1].infer(context=context))
    except (InferenceError, StopIteration) as exc:
        raise UseInferenceDefault from exc

    if isinstance(obj, util.UninferableBase) or isinstance(attr, util.UninferableBase):
        # If one of the arguments is something we can't infer,
        # then also make the result of the getattr call something
        # which is unknown.
        return util.Uninferable, util.Uninferable

    is_string = isinstance(attr, nodes.Const) and isinstance(attr.value, str)
    if not is_string:
        raise UseInferenceDefault

    return obj, attr.value


def infer_getattr(node, context: InferenceContext | None = None):
    """Understand getattr calls.

    If one of the arguments is an Uninferable object, then the
    result will be an Uninferable object. Otherwise, the normal attribute
    lookup will be done.
    """
    obj, attr = _infer_getattr_args(node, context)
    if (
        isinstance(obj, util.UninferableBase)
        or isinstance(attr, util.UninferableBase)
        or not hasattr(obj, "igetattr")
    ):
        return util.Uninferable

    try:
        return next(obj.igetattr(attr, context=context))
    except (StopIteration, InferenceError, AttributeInferenceError):
        if len(node.args) == 3:
            # Try to infer the default and return it instead.
            try:
                return next(node.args[2].infer(context=context))
            except (StopIteration, InferenceError) as exc:
                raise UseInferenceDefault from exc

    raise UseInferenceDefault


def infer_hasattr(node, context: InferenceContext | None = None):
    """Understand hasattr calls.

    This always guarantees three possible outcomes for calling
    hasattr: Const(False) when we are sure that the object
    doesn't have the intended attribute, Const(True) when
    we know that the object has the attribute and Uninferable
    when we are unsure of the outcome of the function call.
    """
    try:
        obj, attr = _infer_getattr_args(node, context)
        if (
            isinstance(obj, util.UninferableBase)
            or isinstance(attr, util.UninferableBase)
            or not hasattr(obj, "getattr")
        ):
            return util.Uninferable
        obj.getattr(attr, context=context)
    except UseInferenceDefault:
        # Can't infer something from this function call.
        return util.Uninferable
    except AttributeInferenceError:
        # Doesn't have it.
        return nodes.Const(False)
    return nodes.Const(True)


def infer_callable(node, context: InferenceContext | None = None):
    """Understand callable calls.

    This follows Python's semantics, where an object
    is callable if it provides an attribute __call__,
    even though that attribute is something which can't be
    called.
    """
    if len(node.args) != 1:
        # Invalid callable call.
        raise UseInferenceDefault

    argument = node.args[0]
    try:
        inferred = next(argument.infer(context=context))
    except (InferenceError, StopIteration):
        return util.Uninferable
    if isinstance(inferred, util.UninferableBase):
        return util.Uninferable
    return nodes.Const(inferred.callable())


def infer_property(
    node: nodes.Call, context: InferenceContext | None = None
) -> objects.Property:
    """Understand `property` class.

    This only infers the output of `property`
    call, not the arguments themselves.
    """
    if len(node.args) < 1:
        # Invalid property call.
        raise UseInferenceDefault

    getter = node.args[0]
    try:
        inferred = next(getter.infer(context=context))
    except (InferenceError, StopIteration) as exc:
        raise UseInferenceDefault from exc

    if not isinstance(inferred, (nodes.FunctionDef, nodes.Lambda)):
        raise UseInferenceDefault

    prop_func = objects.Property(
        function=inferred,
        name="<property>",
        lineno=node.lineno,
        col_offset=node.col_offset,
        # ↓ semantically, the definition of the class of property isn't within
        # node.frame. It's somewhere in the builtins module, but we are special
        # casing it for each "property()" call, so we are making up the
        # definition on the spot, ad-hoc.
        parent=scoped_nodes.SYNTHETIC_ROOT,
    )
    prop_func.postinit(
        body=[],
        args=inferred.args,
        doc_node=getattr(inferred, "doc_node", None),
    )
    return prop_func


def infer_bool(node, context: InferenceContext | None = None):
    """Understand bool calls."""
    if len(node.args) > 1:
        # Invalid bool call.
        raise UseInferenceDefault

    if not node.args:
        return nodes.Const(False)

    argument = node.args[0]
    try:
        inferred = next(argument.infer(context=context))
    except (InferenceError, StopIteration):
        return util.Uninferable
    if isinstance(inferred, util.UninferableBase):
        return util.Uninferable

    bool_value = inferred.bool_value(context=context)
    if isinstance(bool_value, util.UninferableBase):
        return util.Uninferable
    return nodes.Const(bool_value)


def infer_type(node, context: InferenceContext | None = None):
    """Understand the one-argument form of *type*."""
    if len(node.args) != 1:
        raise UseInferenceDefault

    return helpers.object_type(node.args[0], context)


def infer_slice(node, context: InferenceContext | None = None):
    """Understand `slice` calls."""
    args = node.args
    if not 0 < len(args) <= 3:
        raise UseInferenceDefault

    infer_func = partial(util.safe_infer, context=context)
    args = [infer_func(arg) for arg in args]
    for arg in args:
        if not arg or isinstance(arg, util.UninferableBase):
            raise UseInferenceDefault
        if not isinstance(arg, nodes.Const):
            raise UseInferenceDefault
        if not isinstance(arg.value, (type(None), int)):
            raise UseInferenceDefault

    if len(args) < 3:
        # Make sure we have 3 arguments.
        args.extend([None] * (3 - len(args)))

    slice_node = nodes.Slice(
        lineno=node.lineno,
        col_offset=node.col_offset,
        parent=node.parent,
        end_lineno=node.end_lineno,
        end_col_offset=node.end_col_offset,
    )
    slice_node.postinit(*args)
    return slice_node


def _infer_object__new__decorator(
    node: nodes.ClassDef,
    context: InferenceContext | None = None,
) -> Iterator[Instance]:
    # Instantiate class immediately
    # since that's what @object.__new__ does
    return iter((node.instantiate_class(),))


def _infer_object__new__decorator_check(node) -> bool:
    """Predicate before inference_tip.

    Check if the given ClassDef has an @object.__new__ decorator
    """
    if not node.decorators:
        return False

    for decorator in node.decorators.nodes:
        if isinstance(decorator, nodes.Attribute):
            if decorator.as_string() == OBJECT_DUNDER_NEW:
                return True
    return False


def infer_issubclass(
    callnode: nodes.Call, context: InferenceContext | None = None
) -> nodes.Const:
    """Infer issubclass() calls.

    :param callnode: an `issubclass` call
    :param context: the context for the inference
    :returns: Boolean Const value of the `issubclass` call
    :raises UseInferenceDefault: If the node cannot be inferred
    """
    call = arguments.CallSite.from_call(callnode, context=context)
    if call.keyword_arguments:
        # issubclass doesn't support keyword arguments
        raise UseInferenceDefault("TypeError: issubclass() takes no keyword arguments")
    if len(call.positional_arguments) != 2:
        raise UseInferenceDefault(
            f"Expected two arguments, got {len(call.positional_arguments)}"
        )
    # The left hand argument is the obj to be checked
    obj_node, class_or_tuple_node = call.positional_arguments

    try:
        obj_type = next(obj_node.infer(context=context))
    except (InferenceError, StopIteration) as exc:
        raise UseInferenceDefault from exc
    if not isinstance(obj_type, nodes.ClassDef):
        raise UseInferenceDefault(
            f"TypeError: arg 1 must be class, not {type(obj_type)!r}"
        )

    # The right hand argument is the class(es) that the given
    # object is to be checked against.
    try:
        class_container = helpers.class_or_tuple_to_container(
            class_or_tuple_node, context=context
        )
    except InferenceError as exc:
        raise UseInferenceDefault from exc
    try:
        issubclass_bool = helpers.object_issubclass(obj_type, class_container, context)
    except AstroidTypeError as exc:
        raise UseInferenceDefault("TypeError: " + str(exc)) from exc
    except MroError as exc:
        raise UseInferenceDefault from exc
    return nodes.Const(issubclass_bool)


def infer_isinstance(
    callnode: nodes.Call, context: InferenceContext | None = None
) -> nodes.Const:
    """Infer isinstance calls.

    :param callnode: an isinstance call
    :raises UseInferenceDefault: If the node cannot be inferred
    """
    call = arguments.CallSite.from_call(callnode, context=context)
    if call.keyword_arguments:
        # isinstance doesn't support keyword arguments
        raise UseInferenceDefault("TypeError: isinstance() takes no keyword arguments")
    if len(call.positional_arguments) != 2:
        raise UseInferenceDefault(
            f"Expected two arguments, got {len(call.positional_arguments)}"
        )
    # The left hand argument is the obj to be checked
    obj_node, class_or_tuple_node = call.positional_arguments
    # The right hand argument is the class(es) that the given
    # obj is to be check is an instance of
    try:
        class_container = helpers.class_or_tuple_to_container(
            class_or_tuple_node, context=context
        )
    except InferenceError as exc:
        raise UseInferenceDefault from exc
    try:
        isinstance_bool = helpers.object_isinstance(obj_node, class_container, context)
    except AstroidTypeError as exc:
        raise UseInferenceDefault("TypeError: " + str(exc)) from exc
    except MroError as exc:
        raise UseInferenceDefault from exc
    if isinstance(isinstance_bool, util.UninferableBase):
        raise UseInferenceDefault
    return nodes.Const(isinstance_bool)


def infer_len(node: nodes.Call, context: InferenceContext | None = None) -> nodes.Const:
    """Infer length calls.

    :param node: len call to infer
    :param context: node context
    :returns: a Const node with the inferred length, if possible
    """
    call = arguments.CallSite.from_call(node, context=context)
    if call.keyword_arguments:
        raise UseInferenceDefault("TypeError: len() must take no keyword arguments")
    if len(call.positional_arguments) != 1:
        raise UseInferenceDefault(
            "TypeError: len() must take exactly one argument "
            f"({len(call.positional_arguments)}) given"
        )
    [argument_node] = call.positional_arguments

    try:
        return nodes.Const(helpers.object_len(argument_node, context=context))
    except (AstroidTypeError, InferenceError) as exc:
        raise UseInferenceDefault(str(exc)) from exc


def infer_str(node: nodes.Call, context: InferenceContext | None = None) -> nodes.Const:
    """Infer str() calls.

    :param node: str() call to infer
    :param context: node context
    :returns:
        a Const containing a stringified value of str() call if possible, else an empty string
    """
    call = arguments.CallSite.from_call(node, context=context)
    if call.keyword_arguments:
        raise UseInferenceDefault("TypeError: str() must take no keyword arguments")

    fallback = nodes.Const("")

    if not call.positional_arguments:
        return fallback

    # Accept only if all inferred values resolve to the same string
    candidates: set[str] = set()
    try:
        for inferred in call.positional_arguments[0].infer(context=context):
            if not isinstance(inferred, nodes.Const):
                return fallback

            try:
                candidates.add(str(inferred.value))
            except ValueError:
                return fallback
    except InferenceError:
        return fallback

    if len(candidates) == 1:
        return nodes.Const(next(iter(candidates)))
    return fallback


def infer_int(node: nodes.Call, context: InferenceContext | None = None) -> nodes.Const:
    """Infer int() calls.

    :param node: int() call to infer
    :param context: node context
    :returns: a Const containing the integer value of the int() call
    """
    call = arguments.CallSite.from_call(node, context=context)
    if call.keyword_arguments:
        raise UseInferenceDefault("TypeError: int() must take no keyword arguments")

    if call.positional_arguments:
        try:
            first_value = next(call.positional_arguments[0].infer(context=context))
        except (InferenceError, StopIteration) as exc:
            raise UseInferenceDefault(str(exc)) from exc

        if isinstance(first_value, util.UninferableBase):
            raise UseInferenceDefault

        if isinstance(first_value, nodes.Const) and isinstance(
            first_value.value, (int, str)
        ):
            try:
                actual_value = int(first_value.value)
            except ValueError:
                return nodes.Const(0)
            return nodes.Const(actual_value)

    return nodes.Const(0)


def infer_dict_fromkeys(
    node: nodes.Call, context: InferenceContext | None = None
) -> nodes.Dict:
    """Infer dict.fromkeys.

    :param node: dict.fromkeys() call to infer
    :param context: node context
    :returns:
        a Dictionary containing the values that astroid was able to infer.
        In case the inference failed for any reason, an empty dictionary
        will be inferred instead.
    """

    def _build_dict_with_elements(elements: list) -> nodes.Dict:
        new_node = nodes.Dict(
            col_offset=node.col_offset,
            lineno=node.lineno,
            parent=node.parent,
            end_lineno=node.end_lineno,
            end_col_offset=node.end_col_offset,
        )
        new_node.postinit(elements)
        return new_node

    def _unique_const_keys(keys: Iterable[nodes.Const]) -> list[nodes.Const]:
        # dict.fromkeys deduplicates its keys, so keep only the first Const seen
        # for a given value. Emitting one entry per element is wrong
        # (dict.fromkeys("aab") has keys "a", "b") and lets a repeated string
        # balloon the inferred dict.
        seen: dict[object, nodes.Const] = {}
        for key in keys:
            seen.setdefault(key.value, key)
        return list(seen.values())

    call = arguments.CallSite.from_call(node, context=context)
    if call.keyword_arguments:
        raise UseInferenceDefault("TypeError: int() must take no keyword arguments")
    if len(call.positional_arguments) not in {1, 2}:
        raise UseInferenceDefault(
            "TypeError: Needs between 1 and 2 positional arguments"
        )

    default = nodes.Const(None)
    values = call.positional_arguments[0]
    try:
        inferred_values = next(values.infer(context=context))
    except (InferenceError, StopIteration):
        return _build_dict_with_elements([])
    if inferred_values is util.Uninferable:
        return _build_dict_with_elements([])

    # Limit to a couple of potential values, as this can become pretty complicated
    accepted_iterable_elements = (nodes.Const,)
    if isinstance(inferred_values, (nodes.List, nodes.Set, nodes.Tuple)):
        elements = inferred_values.elts
        for element in elements:
            if not isinstance(element, accepted_iterable_elements):
                # Fallback to an empty dict
                return _build_dict_with_elements([])

        elements_with_value = [
            (element, default) for element in _unique_const_keys(elements)
        ]
        return _build_dict_with_elements(elements_with_value)
    if isinstance(inferred_values, nodes.Const) and isinstance(
        inferred_values.value, (str, bytes)
    ):
        # Same cap as the container builders above.
        if len(inferred_values.value) > _MAX_INFERABLE_STR_LEN:
            return _build_dict_with_elements([])
        # Deduplicate the characters/bytes before building Const nodes so that a
        # compact but large string, e.g. dict.fromkeys("x" * 10**8), doesn't
        # materialize one node per character for what is a single-key dict.
        elements_with_value = [
            (nodes.Const(element), default)
            for element in dict.fromkeys(inferred_values.value)
        ]
        return _build_dict_with_elements(elements_with_value)
    if isinstance(inferred_values, nodes.Dict):
        keys = inferred_values.itered()
        for key in keys:
            if not isinstance(key, accepted_iterable_elements):
                # Fallback to an empty dict
                return _build_dict_with_elements([])

        elements_with_value = [
            (element, default) for element in _unique_const_keys(keys)
        ]
        return _build_dict_with_elements(elements_with_value)

    # Fallback to an empty dictionary
    return _build_dict_with_elements([])


def _infer_copy_method(
    node: nodes.Call, context: InferenceContext | None = None
) -> Iterator[CopyResult]:
    assert isinstance(node.func, nodes.Attribute)
    inferred_orig, inferred_copy = itertools.tee(node.func.expr.infer(context=context))
    if all(
        isinstance(
            inferred_node, (nodes.Dict, nodes.List, nodes.Set, objects.FrozenSet)
        )
        for inferred_node in inferred_orig
    ):
        return cast(Iterator[CopyResult], inferred_copy)

    raise UseInferenceDefault


def _is_str_format_call(node: nodes.Call) -> bool:
    """Catch calls to str.format()."""
    if not (isinstance(node.func, nodes.Attribute) and node.func.attrname == "format"):
        return False

    if isinstance(node.func.expr, nodes.Name):
        value = util.safe_infer(node.func.expr)
    else:
        value = node.func.expr

    return isinstance(value, nodes.Const) and isinstance(value.value, str)


def _infer_str_format_call(
    node: nodes.Call, context: InferenceContext | None = None
) -> Iterator[ConstFactoryResult | util.UninferableBase]:
    """Return a Const node based on the template and passed arguments."""
    call = arguments.CallSite.from_call(node, context=context)
    assert isinstance(node.func, (nodes.Attribute, nodes.AssignAttr, nodes.DelAttr))

    value: nodes.Const
    if isinstance(node.func.expr, nodes.Name):
        if not (
            (inferred := util.safe_infer(node.func.expr))
            and isinstance(inferred, nodes.Const)
        ):
            return iter([util.Uninferable])
        value = inferred
    elif isinstance(node.func.expr, nodes.Const):
        value = node.func.expr
    else:  # pragma: no cover
        return iter([util.Uninferable])

    format_template = value.value

    # Get the positional arguments passed
    inferred_positional: list[nodes.Const] = []
    for i in call.positional_arguments:
        one_inferred = util.safe_infer(i, context)
        if not isinstance(one_inferred, nodes.Const):
            return iter([util.Uninferable])
        inferred_positional.append(one_inferred)

    pos_values: list[str] = [i.value for i in inferred_positional]

    # Get the keyword arguments passed
    inferred_keyword: dict[str, nodes.Const] = {}
    for k, v in call.keyword_arguments.items():
        one_inferred = util.safe_infer(v, context)
        if not isinstance(one_inferred, nodes.Const):
            return iter([util.Uninferable])
        inferred_keyword[k] = one_inferred

    keyword_values: dict[str, str] = {k: v.value for k, v in inferred_keyword.items()}

    formatter = _get_bounded_formatter()
    try:
        fields = list(formatter.parse(format_template))
    except ValueError:
        return iter([util.Uninferable])
    if any(spec and util.format_spec_too_large(spec) for _, _, spec, _ in fields):
        return iter([util.Uninferable])

    try:
        formatted_string = formatter.format(
            format_template, *pos_values, **keyword_values
        )
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError):
        # AttributeError: named field in format string was not found in the arguments
        # IndexError: there are too few arguments to interpolate
        # TypeError: Unsupported format string
        # ValueError: Unknown format code
        # OverflowError: "c" with an out-of-range code point, e.g. "{:c}".format(-1)
        return iter([util.Uninferable])

    return iter([nodes.const_factory(formatted_string)])


# ``str``/``bytes`` methods whose result is a constant when the receiver and
# every argument are constants. The fake methods in ``STR_CLASS``/``BYTES_CLASS``
# return a placeholder (``''``, ``b''`` or ``0``) so that the return type is
# known, but inferring that placeholder as the actual value is wrong:
# ``len('abc'.upper())`` inferred to ``0`` and ``'ABC'.lower() == 'abc'``
# inferred to ``False``.
_CONST_STR_BYTES_METHODS = frozenset(
    {
        "capitalize",
        "casefold",
        "center",
        "count",
        "decode",
        "encode",
        "endswith",
        "expandtabs",
        "find",
        "index",
        "join",
        "ljust",
        "lower",
        "lstrip",
        "removeprefix",
        "removesuffix",
        "replace",
        "rfind",
        "rindex",
        "rjust",
        "rstrip",
        "startswith",
        "strip",
        "swapcase",
        "title",
        "upper",
        "zfill",
    }
)


def _is_const_str_bytes_method_call(node: nodes.Call) -> bool:
    return (
        isinstance(node.func, nodes.Attribute)
        and node.func.attrname in _CONST_STR_BYTES_METHODS
    )


def _const_method_argument(
    node: nodes.NodeNG, context: InferenceContext | None
) -> object:
    inferred = util.safe_infer(node, context)
    if isinstance(inferred, nodes.Const):
        return inferred.value
    if isinstance(inferred, (nodes.List, nodes.Tuple)) and all(
        isinstance(element, nodes.Const) for element in inferred.elts
    ):
        # ``join`` accepts a list or tuple of constants and
        # ``startswith``/``endswith`` accept a tuple of constants. Passing
        # the container through lets the real method reject the shapes it
        # does not accept, such as a list given to ``startswith``.
        values = [element.value for element in inferred.elts]
        return values if isinstance(inferred, nodes.List) else tuple(values)
    raise UseInferenceDefault


def _infer_const_str_bytes_method(
    node: nodes.Call, context: InferenceContext | None = None
) -> Iterator[nodes.Const]:
    assert isinstance(node.func, nodes.Attribute)
    method = node.func.attrname
    receiver = util.safe_infer(node.func.expr, context)
    if not (
        isinstance(receiver, nodes.Const) and isinstance(receiver.value, (str, bytes))
    ):
        raise UseInferenceDefault
    if any(isinstance(argument, nodes.Starred) for argument in node.args):
        raise UseInferenceDefault
    argument_values = [
        _const_method_argument(argument, context) for argument in node.args
    ]
    keyword_arguments: dict[str, object] = {}
    for keyword in node.keywords:
        if method not in {"decode", "encode"} or keyword.arg is None:
            raise UseInferenceDefault
        keyword_arguments[keyword.arg] = _const_method_argument(keyword.value, context)
    # Refuse to materialize a huge result during inference, e.g.
    # ``'a'.center(10**9)``. The receiver and arguments are already
    # materialized constants, so only the methods that can expand them
    # need a bound checked before the call.
    if (
        method in {"center", "expandtabs", "ljust", "rjust", "zfill"}
        and argument_values
        and isinstance(argument_values[0], int)
        and argument_values[0] > _MAX_INFERABLE_STR_LEN
    ):
        raise UseInferenceDefault
    if (
        method == "join"
        and argument_values
        and isinstance(argument_values[0], (list, tuple))
    ):
        joined_length = sum(
            len(value)
            for value in argument_values[0]
            if isinstance(value, (str, bytes))
        )
        if joined_length > _MAX_INFERABLE_STR_LEN:
            raise UseInferenceDefault
    if (
        method == "replace"
        and len(argument_values) >= 2
        and isinstance(argument_values[1], (str, bytes))
        and len(receiver.value) * len(argument_values[1]) > _MAX_INFERABLE_STR_LEN
    ):
        raise UseInferenceDefault
    try:
        result = getattr(receiver.value, method)(
            *argument_values, **keyword_arguments
        )
    except (AttributeError, LookupError, OverflowError, TypeError, ValueError):
        # AttributeError: the method does not exist on this type, e.g.
        # ``str.decode`` or ``bytes.casefold``.
        # LookupError: an unknown codec given to ``encode``/``decode``.
        # TypeError/ValueError: an argument the method rejects, or a
        # substring that ``index``/``rindex`` cannot find.
        # Fall back to the placeholder fake method in each case.
        raise UseInferenceDefault from None
    if isinstance(result, (str, bytes)) and len(result) > _MAX_INFERABLE_STR_LEN:
        raise UseInferenceDefault
    return iter([nodes.Const(result)])


# Mapping of builtin name → inference function, consumed by the single
# dispatcher transform registered for ``nodes.Call``. One transform-list entry
# per builtin would run its own predicate on every Call node; the dispatcher
# does the ``isinstance``/name lookup once and routes via this dict.
_BuiltinInferFn = Callable[
    [nodes.Call, InferenceContext | None], SuccessfulInferenceResult | None
]
_BUILTIN_INFERENCE_FUNCS: dict[str, _BuiltinInferFn] = {
    "bool": infer_bool,
    "super": infer_super,
    "callable": infer_callable,
    "property": infer_property,
    "getattr": infer_getattr,
    "hasattr": infer_hasattr,
    "tuple": infer_tuple,
    "set": infer_set,
    "list": infer_list,
    "dict": infer_dict,
    "frozenset": infer_frozenset,
    "type": infer_type,
    "slice": infer_slice,
    "isinstance": infer_isinstance,
    "issubclass": infer_issubclass,
    "len": infer_len,
    "str": infer_str,
    "int": infer_int,
    "dict.fromkeys": infer_dict_fromkeys,
}


def register(manager: AstroidManager) -> None:
    # Builtins inference, through a single dispatcher (#1115)
    manager.register_transform(
        nodes.Call,
        inference_tip(_builtin_dispatch_transform),
        _builtin_dispatch_predicate,
    )

    # Infer object.__new__ calls
    manager.register_transform(
        nodes.ClassDef,
        inference_tip(_infer_object__new__decorator),
        _infer_object__new__decorator_check,
    )

    manager.register_transform(
        nodes.Call,
        inference_tip(_infer_copy_method),
        lambda node: isinstance(node.func, nodes.Attribute)
        and node.func.attrname == "copy",
    )

    manager.register_transform(
        nodes.Call,
        inference_tip(_infer_str_format_call),
        _is_str_format_call,
    )

    manager.register_transform(
        nodes.Call,
        inference_tip(_infer_const_str_bytes_method),
        _is_const_str_bytes_method_call,
    )
