# Test that Slice node has a qname method returning 'builtins.slice'.
f[1:2]  # slice: Slice(lower=Const(value=1), upper=Const(value=2))  # slice.qname(): 'builtins.slice'
