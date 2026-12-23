class A(object):
    def __getitem__(self, index):
        return index
A()[1:]  # inferred: Slice(lower=Const(value=1), upper=None)
