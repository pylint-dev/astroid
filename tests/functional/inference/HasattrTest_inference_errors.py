from missing import Missing

hasattr(Unknown, 'ala')  # inferred: util.Uninferable

hasattr(Missing, 'bala')  # inferred: util.Uninferable
hasattr('portocala', Missing)  # inferred: util.Uninferable
