# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

from __future__ import annotations

from collections.abc import Iterator

from astroid import bases, context, nodes
from astroid.builder import _extract_single_node
from astroid.const import PY313
from astroid.exceptions import InferenceError, UseInferenceDefault
from astroid.inference_tip import inference_tip
from astroid.manager import AstroidManager
from astroid.typing import InferenceResult, SuccessfulInferenceResult

PATH_TEMPLATE = """
from pathlib import Path
Path
"""


class _PathParentsGetItem(nodes.FunctionDef):
    """Custom ``__getitem__`` node for ``pathlib._PathParents``."""

    def __init__(self, orig: nodes.FunctionDef) -> None:
        assert orig.parent is not None
        super().__init__(
            name=orig.name,
            lineno=orig.lineno or 0,
            col_offset=orig.col_offset or 0,
            parent=orig.parent,
            end_lineno=orig.end_lineno,
            end_col_offset=orig.end_col_offset,
        )
        self.postinit(
            args=orig.args,
            body=orig.body,
            decorators=orig.decorators,
            returns=orig.returns,
            type_comment_returns=orig.type_comment_returns,
            type_comment_args=orig.type_comment_args,
            position=orig.position,
            doc_node=orig.doc_node,
            type_params=orig.type_params,
        )
        self.locals = orig.locals
        self._orig = orig

    def infer_call_result(
        self,
        caller: SuccessfulInferenceResult | None,
        context: context.InferenceContext | None = None,
    ) -> Iterator[InferenceResult]:
        if context and context.callcontext and context.callcontext.args:
            index = context.callcontext.args[0]
            if (isinstance(index, nodes.Const) and isinstance(index.value, int)) or (
                isinstance(index, bases.Instance) and index.qname() == "builtins.int"
            ):
                path_cls = next(_extract_single_node(PATH_TEMPLATE).infer())
                if isinstance(path_cls, nodes.ClassDef):
                    return iter([path_cls.instantiate_class()])
        return self._orig.infer_call_result(caller, context)


def _patch_path_parents(node: nodes.ClassDef) -> None:
    getitem = node.locals.get("__getitem__")
    if (
        getitem
        and len(getitem) == 1
        and isinstance(getitem[0], nodes.FunctionDef)
        and not isinstance(getitem[0], _PathParentsGetItem)
        and getitem[0].parent is not None
    ):
        node.locals["__getitem__"] = [_PathParentsGetItem(getitem[0])]


def _looks_like_parents_subscript(node: nodes.Subscript) -> bool:
    if not (
        isinstance(node.value, nodes.Attribute) and node.value.attrname == "parents"
    ):
        return False

    try:
        value = next(node.value.infer())
    except (InferenceError, StopIteration):
        return False
    # TODO: Remove this transform when Python 3.13 support is dropped.
    # Only Python 3.13 returns a plain tuple, built in pathlib._abc,
    # for ``parents``. Every other version returns ``_PathParents``.
    # Only match tuples built by pathlib. Inferred tuples can be
    # parentless, so calling root() on them is not always safe.
    return isinstance(value, nodes.Tuple) and any(
        isinstance(parent, nodes.Module) and parent.name == "pathlib._abc"
        for parent in value.node_ancestors()
    )


def infer_parents_subscript(
    subscript_node: nodes.Subscript, ctx: context.InferenceContext | None = None
) -> Iterator[bases.Instance]:
    if isinstance(subscript_node.slice, nodes.Const):
        path_cls = next(_extract_single_node(PATH_TEMPLATE).infer())
        if isinstance(path_cls, nodes.ClassDef):
            return iter([path_cls.instantiate_class()])

    raise UseInferenceDefault


def register(manager: AstroidManager) -> None:
    if PY313:
        manager.register_transform(
            nodes.Subscript,
            inference_tip(infer_parents_subscript),
            _looks_like_parents_subscript,
        )
    else:
        manager.register_transform(
            nodes.ClassDef,
            _patch_path_parents,
            lambda node: node.qname()
            in {"pathlib._PathParents", "pathlib._local._PathParents"},
        )
