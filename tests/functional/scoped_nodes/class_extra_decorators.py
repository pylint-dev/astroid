class Ala(object):
     def static(self):  # extra_decorators: [Call(func=Name(name='staticmethod'), args=[Name(name='static')])]
         pass
     def class_method(self):  # extra_decorators: [Call(func=Name(name='classmethod'), args=[Name(name='class_method')])]
         pass
     class_method = classmethod(class_method)
     static = staticmethod(static)
