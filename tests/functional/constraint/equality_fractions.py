# Test that equality constraint is satisfied when both operands are fractions.
from fractions import Fraction

x = Fraction(1, 3)
y = Fraction(1, 3)

if x == y:
    x  # inferred: Instance(name='Fraction', _proxied=ClassDef(name='Fraction'))
    y  # inferred: Instance(name='Fraction', _proxied=ClassDef(name='Fraction'))

if x != y:
    x  # inferred: Instance(name='Fraction', _proxied=ClassDef(name='Fraction'))
    y  # inferred: Instance(name='Fraction', _proxied=ClassDef(name='Fraction'))
