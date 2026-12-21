Inference now narrows values with conditions on their length, like
``if len(x) == 1:``, ``if 2 < len(x):`` or ``if not len(x):``. Lists, tuples,
sets, frozensets, dicts, strings and bytes whose length does not pass the
comparison are no longer inferred.

Refs #3392
Closes pylint-dev/pylint#9986
