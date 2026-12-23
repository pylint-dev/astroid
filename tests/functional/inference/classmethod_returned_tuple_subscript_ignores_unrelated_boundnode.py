class A:
    def b(self):
        return 0

    @classmethod
    def c(cls):
        return cls(), 0

class D:
    def e(self):
        self.f = A.c()[0]
        self.f  # inferred: Instance(name='A')
