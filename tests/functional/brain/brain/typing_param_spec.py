from typing import ParamSpec

# +2: targets[0].inferred.igetattr(args): Instance(name='ParamSpecArgs')
# +1: targets[0].inferred.igetattr(kwargs): Instance(name='ParamSpecKwargs')
P = ParamSpec("P")  # targets[0].inferred: Instance(name='ParamSpec')
