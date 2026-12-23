from enum import Enum
from typing import Optional

class A(Enum):  # inferred: ClassDef(name='A')
    B: str = 'B'
