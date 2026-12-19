Nodes
=====

.. _nodes:

Nodes
-----
.. autosummary::
   :toctree: nodes
   :template: autosummary_class.rst

   astroid.nodes.AnnAssign
   astroid.nodes.Arguments
   astroid.nodes.Assert
   astroid.nodes.Assign
   astroid.nodes.AssignAttr
   astroid.nodes.AssignName
   astroid.nodes.AsyncFor
   astroid.nodes.AsyncFunctionDef
   astroid.nodes.AsyncWith
   astroid.nodes.Attribute
   astroid.nodes.AugAssign
   astroid.nodes.Await
   astroid.nodes.BinOp
   astroid.nodes.BoolOp
   astroid.nodes.Break
   astroid.nodes.Call
   astroid.nodes.ClassDef
   astroid.nodes.Compare
   astroid.nodes.Comprehension
   astroid.nodes.Const
   astroid.nodes.Continue
   astroid.nodes.Decorators
   astroid.nodes.DelAttr
   astroid.nodes.DelName
   astroid.nodes.Delete
   astroid.nodes.Dict
   astroid.nodes.DictComp
   astroid.nodes.DictUnpack
   astroid.nodes.EmptyNode
   astroid.nodes.EvaluatedObject
   astroid.nodes.ExceptHandler
   astroid.nodes.Expr
   astroid.nodes.For
   astroid.nodes.FormattedValue
   astroid.nodes.FunctionDef
   astroid.nodes.GeneratorExp
   astroid.nodes.Global
   astroid.nodes.If
   astroid.nodes.IfExp
   astroid.nodes.Import
   astroid.nodes.ImportFrom
   astroid.nodes.Interpolation
   astroid.nodes.JoinedStr
   astroid.nodes.Keyword
   astroid.nodes.Lambda
   astroid.nodes.List
   astroid.nodes.ListComp
   astroid.nodes.Match
   astroid.nodes.MatchAs
   astroid.nodes.MatchCase
   astroid.nodes.MatchClass
   astroid.nodes.MatchMapping
   astroid.nodes.MatchOr
   astroid.nodes.MatchSequence
   astroid.nodes.MatchSingleton
   astroid.nodes.MatchStar
   astroid.nodes.MatchValue
   astroid.nodes.Module
   astroid.nodes.Name
   astroid.nodes.NamedExpr
   astroid.nodes.Nonlocal
   astroid.nodes.ParamSpec
   astroid.nodes.Pass
   astroid.nodes.Raise
   astroid.nodes.Return
   astroid.nodes.Set
   astroid.nodes.SetComp
   astroid.nodes.Slice
   astroid.nodes.Starred
   astroid.nodes.Subscript
   astroid.nodes.TemplateStr
   astroid.nodes.Try
   astroid.nodes.TryStar
   astroid.nodes.Tuple
   astroid.nodes.TypeAlias
   astroid.nodes.TypeVar
   astroid.nodes.TypeVarTuple
   astroid.nodes.UnaryOp
   astroid.nodes.Unknown
   astroid.nodes.While
   astroid.nodes.With
   astroid.nodes.Yield
   astroid.nodes.YieldFrom

Node metadata
-------------

Extra information attached to some nodes, rather than nodes themselves.

.. autosummary::
   :toctree: nodes
   :template: autosummary_class.rst

   astroid.nodes.utils.Position

Function annotations and type comments
--------------------------------------

The location of a type determines which node holds it.
For a comment describing the whole signature, read
``type_comment_args`` and ``type_comment_returns`` on the function::

    >>> import astroid
    >>> fn = astroid.parse("def show(value):  # type: (int) -> str\n    pass").body[0]
    >>> [arg.as_string() for arg in fn.type_comment_args]
    ['int']
    >>> fn.type_comment_returns.as_string()
    'str'

For comments on individual parameters, read ``fn.args.type_comment_args``.
Entries line up with ``fn.args.args``, including a ``None`` for each parameter
without a comment. This keeps an unannotated ``self`` or ``cls`` in its
original position::

    >>> cls = astroid.parse("""
    ... class Example:
    ...     def show(self,
    ...              value,  # type: int
    ...              ):
    ...         pass
    ... """).body[0]
    >>> fn = cls.body[0]
    >>> fn.type_comment_args is None
    True
    >>> [(arg.name, typ.as_string() if typ else None)
    ...  for arg, typ in zip(fn.args.args, fn.args.type_comment_args)]
    [('self', None), ('value', 'int')]

For annotations in the signature, read ``fn.args.annotations`` and
``fn.returns``. Each annotation is an expression node, so you can inspect
its structure or use ``as_string()`` to display it::

    >>> fn = astroid.parse("def show(value: list[int]) -> str: pass").body[0]
    >>> fn.args.annotations[0].as_string(), fn.returns.as_string()
    ('list[int]', 'str')

For positional-only and keyword-only parameters, ``fn.args`` has separate
lists: ``posonlyargs_annotations`` and ``kwonlyargs_annotations`` for annotations,
and ``type_comment_posonlyargs`` and ``type_comment_kwonlyargs`` for comments.

Turning nodes back into code
----------------------------

.. autosummary::
   :toctree: nodes
   :template: autosummary_class.rst

   astroid.nodes.as_string.AsStringVisitor
