The inference of a function now gives what its name is bound to once its decorators are
applied: a descriptor, a wrapper, or ``Uninferable`` for an unknown decorator. A wrapper that
uses ``functools.wraps`` or ``functools.update_wrapper`` still gives the function it wraps.

The forms of ``typing`` that are decorated functions, such as ``typing.Optional``, are now
``astroid.objects.SpecialForm`` instances instead of ``FunctionDef``.

Closes #574
