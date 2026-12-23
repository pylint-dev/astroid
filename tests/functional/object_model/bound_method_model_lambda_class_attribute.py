# A lambda assigned as a class attribute is proxied directly too.
class A:
    test = lambda self: 1
a = A()
a.test.__func__  # inferred: Lambda(name='<lambda>')
getattr(a.test, "__func__")  # inferred: Lambda(name='<lambda>')
