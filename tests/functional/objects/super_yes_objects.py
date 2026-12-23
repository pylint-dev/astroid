from collections import Missing
class A(object):
    def __init__(self):
        super(Missing, self)  # inferred: Instance(name='super')
        super(A, Missing)  # inferred: Instance(name='super')
