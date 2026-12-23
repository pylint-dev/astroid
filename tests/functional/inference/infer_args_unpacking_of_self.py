class A:
    def __init__(*args, **kwargs):
        self, *args = args
        self.data = {1: 2}
        self  # inferred: Instance(name='A')
A().data  # inferred: Dict(items=[[Const(value=1), Const(value=2)]])
