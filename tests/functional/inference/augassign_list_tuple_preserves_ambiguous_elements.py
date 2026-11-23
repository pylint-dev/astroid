def choice(flag):
    if flag:
        return 1
    return 2
values = [0]
values += (choice(True), 3)
values  # inferred: List(elts=[Const(value=0), Unknown(), Const(value=3)])
