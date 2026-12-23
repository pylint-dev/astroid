def _bind(arg):
    return arg.bind

class A(object):
    @property
    def bind(self):
        return 42
    def irrelevant(self):
        # This is important, because it used to trigger
        # a maximum recursion error.
        bind = _bind(self)
        return bind
# +2: inferred.igetattr(bind): Const(value=42)
# +1: inferred.igetattr(bind).scope().extra_decorators: []
A()  # inferred: Instance(name='A')
