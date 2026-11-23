class UnsupportedFormatCharacter(Exception):
    def __init__(self, index):
        Exception.__init__(self, index)
        self.index = index

try:
   1/0
except UnsupportedFormatCharacter as exc:
   # +1: inferred.getattr(index): [AssignAttr(attrname='index', expr=Name(name='self'))]
   exc  # inferred: ExceptionInstance(name='UnsupportedFormatCharacter')
