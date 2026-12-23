# A class attribute bound to another class' lambda "method" infers to a
# bound method instead of raising: the method reaching ``_is_property``
# proxies a ``Lambda`` node, which has no ``decoratornames``.
class A:
    f = lambda self: 42

class B:
    g = A().f

getattr(B(), "g")  # inferred: BoundMethod(name='<lambda>')
B().g  # inferred: BoundMethod(name='<lambda>')
