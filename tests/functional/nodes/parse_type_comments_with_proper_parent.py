# +1: getattr(g)[0]: FunctionDef(args=Arguments(args=[AssignName(name='x')], type_comment_args=[Attribute(attrname='array', expr=Name(name='np'), parent=Expr(parent=Arguments()))]))
class D:
    @staticmethod
    def g(
            x  # type: np.array
    ):
        pass
