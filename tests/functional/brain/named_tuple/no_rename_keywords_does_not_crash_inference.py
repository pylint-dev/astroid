from collections import namedtuple
Tuple = namedtuple("Tuple", "abc def")
Tuple  # inferred: util.Uninferable
