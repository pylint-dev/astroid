from typing import TypedDict
# +1: bases[0].inferred: ClassDef(name='TypedDict', locals={'__call__': [Name(name='dict')]})
class CustomTD(TypedDict):  # bases[0].inferred.bases[0].inferred: ClassDef(name='dict')
    var: int
CustomTD(var=1)  # inferred.callable(): True
