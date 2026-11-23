class Test(object):
    def __init__(self):
        super(Lala, self)  # inferred: Instance(name='super')
        super(Test, lala)  # inferred: Instance(name='super')
