# Test that other statistics functions are not affected by our brain module.
import statistics
# +1: <3.14: inferred: [Instance(name='float'), Instance(name='int'), util.Uninferable]
statistics.mean([1, 2, 3, 4, 5])  # >=3.14: inferred: [Instance(name='int'), util.Uninferable]
