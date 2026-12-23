class Foo:
    def _format(self):
        pass

    def format(self):
        self.format = self._format
        self.format()
# +1: inferred.ancestors().lookup('format')[1]: [FunctionDef(name='format')]
Foo  # inferred: ClassDef(name='Foo')
