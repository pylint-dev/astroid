class First(object): pass
class Second(First): pass
class Third(First):
    def test(self):
        # +1: inferred: Super(mro_pointer=ClassDef(name='Third'), type=Instance(name='Third'))
        super(Third, self)
        # +1: inferred: Super(mro_pointer=ClassDef(name='Second'), type=Instance(name='Third'))
        super(Second, self)

        # mro position and the type
        # +1: inferred: Super(mro_pointer=ClassDef(name='Third'), type=ClassDef(name='Third'))
        super(Third, Third)
        # +1: inferred: Super(mro_pointer=ClassDef(name='Third'), type=ClassDef(name='Second'))
        super(Third, Second)
        # +1: inferred: Super(mro_pointer=ClassDef(name='Fourth'), type=ClassDef(name='Fourth'))
        super(Fourth, Fourth)

class Fourth(Third):
    pass
