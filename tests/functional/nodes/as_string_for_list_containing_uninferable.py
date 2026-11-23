# +2: body[0].value.inferred: List(elts=[util.Uninferable])
# +1: body[0].value.inferred.as_string(): '[Uninferable]'
def foo():  # body[0].value.as_string(): '[arg] * 1'
    bar = [arg] * 1
