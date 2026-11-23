# Regression test for __init__ mangling for non dataclasses.
#
# Regression test against changes tested in test_dataclass_with_multiple_inheritance
from dataclasses import dataclass

@dataclass
class DataclassParent:
    _abc: int = 1


class NotADataclassParent:
    ef: int = 2


class FirstChild(DataclassParent, NotADataclassParent):
    ghi: int = 3


class SecondChild(DataclassParent, NotADataclassParent):
    ghi: int = 3

    def __init__(self, ef: int = 3):
        self.ef = ef


class ThirdChild(NotADataclassParent, DataclassParent):
    ghi: int = 3

    def __init__(self, ef: int = 3):
        self.ef = ef

# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='DataclassParent'))
FirstChild.__init__  # inferred.args: 'self, _abc: int = 1'
# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='SecondChild'))
SecondChild.__init__  # inferred.args: 'self, ef: int = 3'
# +1: inferred.args: 'self, ef: int = 3'
ThirdChild.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='ThirdChild'))
