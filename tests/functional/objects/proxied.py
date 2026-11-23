class Super(object):
    def __init__(self):
        # +1: inferred._proxied.qname(): 'builtins.super'
        super(Super, self)  # inferred: Super(_proxied=ClassDef(name='super'))
