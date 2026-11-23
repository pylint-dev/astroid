from collections import namedtuple
Tuple = namedtuple("Tuple", [123, 456])
Tuple  # inferred: util.Uninferable
