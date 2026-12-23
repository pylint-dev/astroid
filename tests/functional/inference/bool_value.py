import collections
collections_module = collections  # inferred: Module(name='collections')  # inferred.bool_value(): True
def function(): pass  # bool_value(): True
class Class(object):  # bool_value(): True
    def method(self): pass
dict_comp = {x:y for (x, y) in ((1, 2), (2, 3))}  # inferred: util.Uninferable
set_comp = {x for x in range(10)}  # inferred: util.Uninferable
list_comp = [x for x in range(10)]  # inferred: util.Uninferable
lambda_func = lambda: None  # inferred: Lambda(name='<lambda>')
unbound_method = Class.method  # inferred: UnboundMethod(name='method', parent=ClassDef(name='Class'))
instance = Class()
bound_method = instance.method  # inferred: BoundMethod(name='method', parent=ClassDef(name='Class'))
def generator_func():
     yield
def true_value():
     return True
generator = generator_func()  # inferred: Generator(name='generator', parent=FunctionDef(name='generator_func'))
bin_op = 1 + 2  # value.bool_value(): util.Uninferable
bool_op = x and y  # value.bool_value(): util.Uninferable
callfunc = test()  # value.bool_value(): util.Uninferable
good_callfunc = true_value()  # inferred: Const(value=True)  # inferred.bool_value(): True
compare = 2 < 3  # value.bool_value(): util.Uninferable
const_str_true = 'testconst'
const_str_false = ''
