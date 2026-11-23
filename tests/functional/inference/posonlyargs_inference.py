class A:
    method = lambda self, b, /, c: b + c

    def __init__(self, other=(), /, **kw):
        self  # inferred: Instance(name='A')
A()  # inferred: Instance(name='A')
A().method  # inferred: BoundMethod(name='<lambda>', type='method')
