class A(object): pass
class B(A): pass
class C(A): pass
class E(C, B):
    def __init__(self):
        # +1: inferred.super_mro(): [ClassDef(name='C'), ClassDef(name='B'), ClassDef(name='A'), ClassDef(name='object')]
        super(E, self)  # inferred: Super()
        # +1: inferred.super_mro(): [ClassDef(name='B'), ClassDef(name='A'), ClassDef(name='object')]
        super(C, self)  # inferred: Super()
        # +1: inferred.super_mro(): [ClassDef(name='A'), ClassDef(name='object')]
        super(B, self)  # inferred: Super()

        super(B, 1)  # inferred: Super()  # inferred.super_mro(): SuperError()
        super(1, B)  # inferred: Super()  # inferred.super_mro(): SuperError()
