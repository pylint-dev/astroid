from typing import NamedTuple

Bar = NamedTuple("bar", [])

Bar()  # inferred: Instance(name='bar')
