class A:
    @property
    def test(self):
        '''Docstring'''
        return 42

A.test  # inferred: Property(name='test', parent=ClassDef(name='A'), doc_node=Const(value='Docstring'))
