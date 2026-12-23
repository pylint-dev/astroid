class APropert():
    @property
    def property(self):
        return self
APropert().property  # inferred: Instance(name='APropert')
