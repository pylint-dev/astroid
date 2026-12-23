# Regression test for dataclasses with default values.
#
# Reported in https://github.com/pylint-dev/pylint/issues/7425
from dataclasses import dataclass
from typing import Union

@dataclass
class BadExampleParentClass:
    xyz: Union[str, int]

@dataclass
class BadExampleClass(BadExampleParentClass):
    xyz: str = ""

# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='BadExampleClass'))
BadExampleClass.__init__  # inferred.args: "self, xyz: str = ''"

@dataclass
class GoodExampleParentClass:
    xyz: str

@dataclass
class GoodExampleClass(GoodExampleParentClass):
    xyz: str = ""

# +1: inferred: UnboundMethod(name='__init__', parent=ClassDef(name='GoodExampleClass'))
GoodExampleClass.__init__  # inferred.args: "self, xyz: str = ''"
