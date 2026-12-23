# Assigned_stmts for MatchStar not yet implemented.
#
# Test the result is 'Uninferable' and no exception is raised.
var = (0, 1, 2)
match var:
    # +1: match: MatchCase(pattern=MatchSequence(patterns=[_, _, MatchStar(name=AssignName(name='rest')), *_]))
    case (0, 1, *rest):  # pattern.patterns[2].name.assigned_stmts(): util.Uninferable
        pass
