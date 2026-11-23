class DummyContext(object):
    def __enter__(self):
        return self
    def __exit__(self, ex_type, ex_value, ex_tb):
        return True

if False:
    with DummyContext() as con:
        pass

with DummyContext() as con:
    con.__enter__  # inferred: BoundMethod(name='__enter__', parent=ClassDef(name='DummyContext'))
