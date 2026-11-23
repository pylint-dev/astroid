from unknown import Unknown
for a, *b in something:
    b  # inferred: util.Uninferable
for a, *b in Unknown:
    b  # inferred: util.Uninferable
for a, *b in (1):
    b  # inferred: util.Uninferable
