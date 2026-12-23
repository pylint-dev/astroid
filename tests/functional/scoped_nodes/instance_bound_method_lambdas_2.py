# Test the fact that a method which is a lambda built from
# a factory is well inferred as a bound method (bug pylint 2594).
def lambda_factory():
    return lambda self: print("Hello world")

# +1: inferred.igetattr(f2): Lambda(name='<lambda>')
class MyClass(object):  # inferred: ClassDef(name='MyClass')
    f2 = lambda_factory()

# +1: inferred.igetattr(f2): BoundMethod(name='<lambda>')
MyClass()  # inferred: Instance(name='MyClass')
