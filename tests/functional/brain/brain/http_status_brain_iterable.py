# Astroid inference of `http.HTTPStatus` is an iterable subclass of `enum.IntEnum`
import http
# +2: inferred.ancestors: ['enum.IntEnum', 'builtins.int', 'builtins.object', 'enum.ReprEnum', 'enum.Enum']
# +1: inferred.getattr(__iter__): [BoundMethod(name='__iter__', parent=ClassDef(name='EnumType'))]
http.HTTPStatus  # inferred: ClassDef(name='HTTPStatus')
