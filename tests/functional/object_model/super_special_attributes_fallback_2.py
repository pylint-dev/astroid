class Base:
    def method(self):
        return super().__thisclass__
Base().method()  # inferred: ClassDef(name='Base')
