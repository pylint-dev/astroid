class A:
    @b(lambda self: __(self))  # inferred: Instance(name='A')
    def d(self):
        pass
