Inference now narrows values with conditions on their length, like
``if len(x) == 1:``, ``if 2 < len(x):`` or ``if not len(x):``. Lists, tuples,
sets, frozensets, dicts, strings and bytes whose length does not pass the
comparison are no longer inferred.

A value that was wrongly inferred can become the only one left after such a
condition, and then be trusted more than before. This happens for an attribute
set in a loop over pairs, like ``for cls, data in pairs: cls().data = data``:
each class gets the data of every pair.

Refs #3392
Closes pylint-dev/pylint#9986
