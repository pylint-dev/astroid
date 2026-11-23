# Originally reported in https://github.com/pylint-dev/pylint/issues/8897
#
# Test that a user-defined enum class is inferred when it subclasses
# another user-defined enum class.
from enum import StrEnum

# +2: locals: ['RED', '__annotations__', '__members__', '__module__', '__qualname__', '_value2member_map_', 'name']
# +1: match: ClassDef(locals={'__members__': [Dict(items=[[Const(value='RED'), Name(name='RED')]]), *_]})
class Color(StrEnum):
    RED = "red"


Color.RED.value  # inferred: Const(value='red')
