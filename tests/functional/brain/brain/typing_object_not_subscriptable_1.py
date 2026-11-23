# Hashable is not subscriptable
import typing
typing.Hashable[int]  # inferred: InferenceError()
