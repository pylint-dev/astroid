# Test that we generate correct line numbers for f-strings.
def func_foo(arg_bar, arg_foo):
    dict_foo = {}

    # +1: match: JoinedStr(lineno=6, values=[FormattedValue(lineno=6, value=Attribute(lineno=6))])
    f'{arg_bar.attr_bar}'
