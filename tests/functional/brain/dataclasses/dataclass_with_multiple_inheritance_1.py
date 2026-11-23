# Regression test for dataclasses with multiple inheritance.
#
# Reported in https://github.com/pylint-dev/pylint/issues/7427
# Reported in https://github.com/pylint-dev/pylint/issues/7434
from dataclasses import dataclass

@dataclass
class BaseParent:
    _abc: int = 1

@dataclass
class AnotherParent:
    ef: int = 2

@dataclass
class FirstChild(BaseParent, AnotherParent):
    ghi: int = 3

@dataclass
class ConvolutedParent(AnotherParent):
    '''Convoluted Parent'''

@dataclass
class SecondChild(BaseParent, ConvolutedParent):
    jkl: int = 4

@dataclass
class OverwritingParent:
    ef: str = "2"

@dataclass
class OverwrittenChild(OverwritingParent, AnotherParent):
    '''Overwritten Child'''

@dataclass
class OverwritingChild(BaseParent, AnotherParent):
    _abc: float = 1.0
    ef: float = 2.0

class NotADataclassParent:
    ef: int = 2

@dataclass
class ChildWithMixedParents(BaseParent, NotADataclassParent):
    ghi: int = 3

# +1: inferred.args: 'self, ef: int = 2, _abc: int = 1, ghi: int = 3'
FirstChild.__init__  # inferred: UnboundMethod(name='__init__', parent=ClassDef(name='FirstChild'))
# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='SecondChild'))
SecondChild.__init__  # inferred.args: 'self, ef: int = 2, _abc: int = 1, jkl: int = 4'
# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='OverwrittenChild'))
OverwrittenChild.__init__  # inferred.args: "self, ef: str = '2'"
# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='OverwritingChild'))
OverwritingChild.__init__  # inferred.args: 'self, ef: float = 2.0, _abc: float = 1.0'
# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='ChildWithMixedParents'))
ChildWithMixedParents.__init__  # inferred.args: 'self, _abc: int = 1, ghi: int = 3'
