# +2: inferred.igetattr(lam): Lambda(name='<lambda>')
# +1: inferred.igetattr(not_method): Lambda(name='<lambda>')
class Test(object):  # inferred: ClassDef(name='Test')
    lam = lambda self: self
    not_method = lambda xargs: xargs
# +2: inferred.igetattr(lam): BoundMethod(name='<lambda>')
# +1: inferred.igetattr(not_method): Lambda(name='<lambda>')
Test()  # inferred: Instance(name='Test')
