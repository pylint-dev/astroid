The truthiness of ``and`` and ``or`` is now known when their value is not:
whatever ``apple`` is, ``apple and 0`` is false and ``apple or 1`` is true.
``not``, ``bool()`` and conditional expressions such as ``"cat" if apple and 0
else "dog"`` use it.

Refs #3537
