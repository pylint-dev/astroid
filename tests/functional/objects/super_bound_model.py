class First(object):
    def method(self):
        pass
    @classmethod
    def class_method(cls):
        pass
class Super_Type_Type(First):
    def method(self):
        # +1: inferred: FunctionDef(name='method', parent=ClassDef(name='First'))
        super(Super_Type_Type, Super_Type_Type).method
        # +1: inferred: BoundMethod(name='class_method', parent=ClassDef(name='First'), bound=ClassDef(name='First'), type='classmethod')
        super(Super_Type_Type, Super_Type_Type).class_method
    @classmethod
    def class_method(cls):
        # +1: inferred: FunctionDef(name='method', parent=ClassDef(name='First'))
        super(Super_Type_Type, Super_Type_Type).method
        # +1: inferred: BoundMethod(name='class_method', parent=ClassDef(name='First'), bound=ClassDef(name='First'), type='classmethod')
        super(Super_Type_Type, Super_Type_Type).class_method

class Super_Type_Object(First):
    def method(self):
        # +1: inferred: BoundMethod(name='method', parent=ClassDef(name='First'), bound=ClassDef(name='First'), type='method')
        super(Super_Type_Object, self).method
        # +1: inferred: BoundMethod(name='class_method', parent=ClassDef(name='First'), bound=ClassDef(name='First'), type='classmethod')
        super(Super_Type_Object, self).class_method
