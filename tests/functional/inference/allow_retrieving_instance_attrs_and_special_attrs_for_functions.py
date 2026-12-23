class A:
    def test(self):
        "a"
    # Add `__doc__` to `FunctionDef.instance_attrs` via an `AugAssign`
    test.__doc__ += 'b'
    # +1: inferred.getattr(__doc__): [AssignAttr(attrname='__doc__', expr=Name(name='test')), Const(value='a')]
    test  # inferred: FunctionDef(name='test', parent=ClassDef(name='A'))
