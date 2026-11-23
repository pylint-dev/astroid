class My(type):
    @staticmethod
    def test(args):
        args  # inferred: util.Uninferable
