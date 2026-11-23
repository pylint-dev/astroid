class PropertyWithSetter:
    @property
    def host(self):
        return self._host

    @host.setter
    def host(self, value: str):
        self._host = value

# +1: inferred: [BoundMethod(name='host', parent=ClassDef(name='PropertyWithSetter')), util.Uninferable]
PropertyWithSetter().host
