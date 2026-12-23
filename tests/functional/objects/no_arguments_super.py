class First(object): pass
class Second(First):
    def test(self):
        # +1: inferred: Super(mro_pointer=ClassDef(name='Second'), type=Instance(name='Second'))
        super()
    @classmethod
    def test_classmethod(cls):
        # +1: inferred: Super(mro_pointer=ClassDef(name='Second'), type=ClassDef(name='Second'))
        super()
