from unknown import unknown
callable(unknown)  # inferred: util.Uninferable
def test():
    return unknown
callable(test())  # inferred: util.Uninferable
