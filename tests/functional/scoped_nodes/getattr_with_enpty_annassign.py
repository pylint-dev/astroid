class Parent:
    attr: int = 2

class Child(Parent):  # getattr(attr): [AssignName(name='attr', lineno=2)]
    attr: int
