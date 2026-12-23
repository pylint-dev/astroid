from unknown import unknown, any, not_any
0 and unknown  # inferred: util.Uninferable
unknown or 0  # inferred: util.Uninferable
any or not_any and unknown  # inferred: util.Uninferable
