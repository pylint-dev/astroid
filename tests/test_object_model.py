# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

import unittest
import xml

import pytest

import astroid
from astroid import bases, builder, nodes, objects, util
from astroid.exceptions import AttributeInferenceError, InferenceError

try:
    import six  # type: ignore[import]  # pylint: disable=unused-import

    HAS_SIX = True
except ImportError:
    HAS_SIX = False


class InstanceModelTest(unittest.TestCase):
    def test_instance_special_model(self) -> None:
        ast_nodes = builder.extract_node(
            """
        class A:
            "test"
            def __init__(self):
                self.a = 42
        a = A()
        a.__class__ #@
        a.__module__ #@
        a.__doc__ #@
        a.__dict__ #@
        """,
            module_name="fake_module",
        )
        assert isinstance(ast_nodes, list)
        cls = next(ast_nodes[0].infer())
        self.assertIsInstance(cls, nodes.ClassDef)
        self.assertEqual(cls.name, "A")

        module = next(ast_nodes[1].infer())
        self.assertIsInstance(module, nodes.Const)
        self.assertEqual(module.value, "fake_module")

        doc = next(ast_nodes[2].infer())
        self.assertIsInstance(doc, nodes.Const)
        self.assertEqual(doc.value, "test")

        dunder_dict = next(ast_nodes[3].infer())
        self.assertIsInstance(dunder_dict, nodes.Dict)
        attr = next(dunder_dict.getitem(nodes.Const("a")).infer())
        self.assertIsInstance(attr, nodes.Const)
        self.assertEqual(attr.value, 42)

    def test_instance_dunder_new_accepts_explicit_class(self) -> None:
        """``__new__`` is a static method: the class is passed explicitly.

        Regression test for https://github.com/pylint-dev/pylint/issues/8325
        """
        ast_nodes = builder.extract_node("""
        class A:
            def clone(self):
                return self.__new__(type(self))

        a = A()
        a.__new__ #@
        a.clone() #@
        """)
        assert isinstance(ast_nodes, list)
        dunder_new = next(ast_nodes[0].infer())
        self.assertIsInstance(dunder_new, astroid.BoundMethod)
        self.assertEqual(dunder_new.implicit_parameters(), 0)
        # The first parameter is the class, the others absorb whatever a
        # ``__new__`` we can't model precisely is called with.
        self.assertEqual(dunder_new.argnames(), ["cls", "args", "kwargs"])
        self.assertIsNotNone(dunder_new.args.vararg)
        self.assertIsNotNone(dunder_new.args.kwarg)

        inferred = next(ast_nodes[1].infer())
        self.assertIsInstance(inferred, astroid.Instance)
        self.assertEqual(inferred.name, "A")

    @pytest.mark.xfail(reason="Instance lookup cannot override object model")
    def test_instance_local_attributes_overrides_object_model(self):
        # The instance lookup needs to be changed in order for this to work.
        ast_node = builder.extract_node("""
        class A:
            @property
            def __dict__(self):
                  return []
        A().__dict__
        """)
        inferred = next(ast_node.infer())
        self.assertIsInstance(inferred, nodes.List)
        self.assertEqual(inferred.elts, [])


class BoundMethodModelTest(unittest.TestCase):
    def test_bound_method_model(self) -> None:
        ast_nodes = builder.extract_node("""
        class A:
            def test(self): pass
        a = A()
        a.test.__func__ #@
        a.test.__self__ #@
        """)
        assert isinstance(ast_nodes, list)
        func = next(ast_nodes[0].infer())
        self.assertIsInstance(func, nodes.FunctionDef)
        self.assertEqual(func.name, "test")

        self_ = next(ast_nodes[1].infer())
        self.assertIsInstance(self_, astroid.Instance)
        self.assertEqual(self_.name, "A")

    def test_bound_method_model_classmethod_on_class(self) -> None:
        """A classmethod accessed on its class proxies the function directly.

        Reported in https://github.com/pylint-dev/pylint/issues/11198, where
        ``getattr()`` on ``__func__`` aborted the whole pylint run.
        """
        ast_nodes = builder.extract_node("""
        class A:
            @classmethod
            def test(cls): pass
        A.test.__func__ #@
        getattr(A.test, "__func__") #@
        A.test.__self__ #@
        """)
        assert isinstance(ast_nodes, list)
        for node in ast_nodes[:2]:
            func = next(node.infer())
            self.assertIsInstance(func, nodes.FunctionDef)
            self.assertEqual(func.name, "test")

        self_ = next(ast_nodes[2].infer())
        self.assertIsInstance(self_, nodes.ClassDef)
        self.assertEqual(self_.name, "A")

    def test_bound_method_model_lambda_class_attribute(self) -> None:
        """A lambda assigned as a class attribute is proxied directly too."""
        ast_nodes = builder.extract_node("""
        class A:
            test = lambda self: 1
        a = A()
        a.test.__func__ #@
        getattr(a.test, "__func__") #@
        """)
        assert isinstance(ast_nodes, list)
        for node in ast_nodes:
            func = next(node.infer())
            self.assertIsInstance(func, nodes.Lambda)


class UnboundMethodModelTest(unittest.TestCase):
    def test_unbound_method_model(self) -> None:
        ast_nodes = builder.extract_node("""
        class A:
            def test(self): pass
        t = A.test
        t.__class__ #@
        t.__func__ #@
        t.__self__ #@
        t.im_class #@
        t.im_func #@
        t.im_self #@
        t.__doc__ #@
        """)
        assert isinstance(ast_nodes, list)
        cls = next(ast_nodes[0].infer())
        self.assertIsInstance(cls, nodes.ClassDef)
        unbound_name = "function"

        self.assertEqual(cls.name, unbound_name)

        func = next(ast_nodes[1].infer())
        self.assertIsInstance(func, nodes.FunctionDef)
        self.assertEqual(func.name, "test")

        self_ = next(ast_nodes[2].infer())
        self.assertIsInstance(self_, nodes.Const)
        self.assertIsNone(self_.value)

        self.assertEqual(cls.name, next(ast_nodes[3].infer()).name)
        self.assertEqual(func, next(ast_nodes[4].infer()))
        self.assertIsNone(next(ast_nodes[5].infer()).value)

        doc = next(ast_nodes[6].infer())
        self.assertIsInstance(doc, nodes.Const)
        self.assertIsNone(doc.value)


class ClassModelTest(unittest.TestCase):
    def test_priority_to_local_defined_values(self) -> None:
        ast_node = builder.extract_node("""
        class A:
            __doc__ = "first"
        A.__doc__ #@
        """)
        inferred = next(ast_node.infer())
        self.assertIsInstance(inferred, nodes.Const)
        self.assertEqual(inferred.value, "first")

    def test_class_dunder_new_with_unknown_ancestor(self) -> None:
        """``super().__new__(cls)`` falls back to the object model when an
        ancestor cannot be inferred; the explicit class must fill the first
        parameter and extra arguments must be accepted.

        Regression test for https://github.com/pylint-dev/pylint/issues/8325
        """
        ast_nodes = builder.extract_node("""
        from missing import Base

        class A(Base):
            def __new__(cls, value):
                super().__new__ #@
                return super().__new__(cls)

        class B(Base):
            @classmethod
            def make(cls):
                return cls.__new__(cls)

        B.__new__ #@
        A(1) #@
        B.make() #@
        """)
        assert isinstance(ast_nodes, list)
        for node in ast_nodes[:2]:
            dunder_new = next(node.infer())
            self.assertIsInstance(dunder_new, astroid.BoundMethod)
            self.assertEqual(dunder_new.implicit_parameters(), 0)
            self.assertEqual(dunder_new.argnames(), ["cls", "args", "kwargs"])

        for node, name in zip(ast_nodes[2:], ["A", "B"]):
            inferred = next(node.infer())
            self.assertIsInstance(inferred, astroid.Instance)
            self.assertEqual(inferred.name, name)

    def test_class_model_correct_mro_subclasses_proxied(self) -> None:
        ast_nodes = builder.extract_node("""
        class A(object):
            pass
        A.mro #@
        A.__subclasses__ #@
        """)
        for node in ast_nodes:
            inferred = next(node.infer())
            self.assertIsInstance(inferred, astroid.BoundMethod)
            self.assertIsInstance(inferred._proxied, nodes.FunctionDef)
            self.assertIsInstance(inferred.bound, nodes.ClassDef)
            self.assertEqual(inferred.bound.name, "type")

    def test_class_model(self) -> None:
        ast_nodes = builder.extract_node(
            """
        class A(object):
            "test"

        class B(A): pass
        class C(A): pass

        A.__module__ #@
        A.__name__ #@
        A.__qualname__ #@
        A.__doc__ #@
        A.__mro__ #@
        A.mro() #@
        A.__bases__ #@
        A.__class__ #@
        A.__dict__ #@
        A.__subclasses__() #@
        """,
            module_name="fake_module",
        )
        assert isinstance(ast_nodes, list)
        module = next(ast_nodes[0].infer())
        self.assertIsInstance(module, nodes.Const)
        self.assertEqual(module.value, "fake_module")

        name = next(ast_nodes[1].infer())
        self.assertIsInstance(name, nodes.Const)
        self.assertEqual(name.value, "A")

        qualname = next(ast_nodes[2].infer())
        self.assertIsInstance(qualname, nodes.Const)
        self.assertEqual(qualname.value, "fake_module.A")

        doc = next(ast_nodes[3].infer())
        self.assertIsInstance(doc, nodes.Const)
        self.assertEqual(doc.value, "test")

        mro = next(ast_nodes[4].infer())
        self.assertIsInstance(mro, nodes.Tuple)
        self.assertEqual([cls.name for cls in mro.elts], ["A", "object"])

        called_mro = next(ast_nodes[5].infer())
        self.assertEqual(called_mro.elts, mro.elts)

        base_nodes = next(ast_nodes[6].infer())
        self.assertIsInstance(base_nodes, nodes.Tuple)
        self.assertEqual([cls.name for cls in base_nodes.elts], ["object"])
        self.assertIsInstance(base_nodes.parent, nodes.ClassDef)
        self.assertEqual(base_nodes.root().name, "fake_module")

        cls = next(ast_nodes[7].infer())
        self.assertIsInstance(cls, nodes.ClassDef)
        self.assertEqual(cls.name, "type")

        cls_dict = next(ast_nodes[8].infer())
        self.assertIsInstance(cls_dict, nodes.Dict)

        subclasses = next(ast_nodes[9].infer())
        self.assertIsInstance(subclasses, nodes.List)
        self.assertEqual([cls.name for cls in subclasses.elts], ["B", "C"])

    def test_class_bases_has_module_root(self) -> None:
        """Regression test for pylint-dev/pylint#11491.

        Inferring ``Class.__bases__`` must return a Tuple parented to the class so
        callers can safely use ``.root()`` (e.g. pylint's stdlib checker).
        """
        node = builder.extract_node("""
            class C:
                pass
            C.__bases__  #@
            """)
        inferred = next(node.infer())
        self.assertIsInstance(inferred, nodes.Tuple)
        self.assertIsInstance(inferred.parent, nodes.ClassDef)
        self.assertEqual(inferred.parent.name, "C")
        # Must not raise AssertionError from NodeNG.root().
        self.assertIsInstance(inferred.root(), nodes.Module)


class ModuleModelTest(unittest.TestCase):
    def test_priority_to_local_defined_values(self) -> None:
        ast_node = astroid.parse("""
        __file__ = "mine"
        """)
        file_value = next(ast_node.igetattr("__file__"))
        self.assertIsInstance(file_value, nodes.Const)
        self.assertEqual(file_value.value, "mine")

    def test__path__not_a_package(self) -> None:
        ast_node = builder.extract_node("""
        import sys
        sys.__path__ #@
        """)
        with self.assertRaises(InferenceError):
            next(ast_node.infer())

    def test_module_model(self) -> None:
        ast_nodes = builder.extract_node("""
        import xml
        xml.__path__ #@
        xml.__name__ #@
        xml.__doc__ #@
        xml.__file__ #@
        xml.__spec__ #@
        xml.__loader__ #@
        xml.__cached__ #@
        xml.__package__ #@
        xml.__dict__ #@
        xml.__init__ #@
        xml.__new__ #@

        xml.__subclasshook__ #@
        xml.__str__ #@
        xml.__sizeof__ #@
        xml.__repr__ #@
        xml.__reduce__ #@

        xml.__setattr__ #@
        xml.__reduce_ex__ #@
        xml.__lt__ #@
        xml.__le__ #@
        xml.__eq__ #@
        xml.__ne__ #@
        xml.__ge__ #@
        xml.__gt__ #@
        xml.__format__ #@
        xml.__delattr__ #@
        xml.__getattribute__ #@
        xml.__hash__ #@
        xml.__dir__ #@
        xml.__call__ #@
        xml.__closure__ #@
        """)
        assert isinstance(ast_nodes, list)
        path = next(ast_nodes[0].infer())
        self.assertIsInstance(path, nodes.List)
        self.assertIsInstance(path.elts[0], nodes.Const)
        self.assertEqual(path.elts[0].value, xml.__path__[0])

        name = next(ast_nodes[1].infer())
        self.assertIsInstance(name, nodes.Const)
        self.assertEqual(name.value, "xml")

        doc = next(ast_nodes[2].infer())
        self.assertIsInstance(doc, nodes.Const)
        self.assertEqual(doc.value, xml.__doc__)

        file_ = next(ast_nodes[3].infer())
        self.assertIsInstance(file_, nodes.Const)
        self.assertEqual(file_.value, xml.__file__.replace(".pyc", ".py"))

        for ast_node in ast_nodes[4:7]:
            inferred = next(ast_node.infer())
            self.assertIs(inferred, astroid.Uninferable)

        package = next(ast_nodes[7].infer())
        self.assertIsInstance(package, nodes.Const)
        self.assertEqual(package.value, "xml")

        dict_ = next(ast_nodes[8].infer())
        self.assertIsInstance(dict_, nodes.Dict)

        init_ = next(ast_nodes[9].infer())
        assert isinstance(init_, bases.BoundMethod)
        init_result = next(
            init_.infer_call_result(
                nodes.Call(
                    parent=None,
                    lineno=None,
                    col_offset=None,
                    end_lineno=None,
                    end_col_offset=None,
                )
            )
        )
        assert isinstance(init_result, nodes.Const)
        assert init_result.value is None

        new_ = next(ast_nodes[10].infer())
        assert isinstance(new_, bases.BoundMethod)

        # Inherited attributes return Uninferable.
        for ast_node in ast_nodes[11:29]:
            inferred = next(ast_node.infer())
            self.assertIs(inferred, astroid.Uninferable)

        # Attributes that don't exist on modules raise InferenceError.
        for ast_node in ast_nodes[29:31]:
            with pytest.raises(InferenceError):
                next(ast_node.infer())


class FunctionModelTest(unittest.TestCase):
    def test_partial_descriptor_support(self) -> None:
        bound, result = builder.extract_node("""
        class A(object): pass
        def test(self): return 42
        f = test.__get__(A(), A)
        f #@
        f() #@
        """)
        bound = next(bound.infer())
        self.assertIsInstance(bound, astroid.BoundMethod)
        self.assertEqual(bound._proxied._proxied.name, "test")
        result = next(result.infer())
        self.assertIsInstance(result, nodes.Const)
        self.assertEqual(result.value, 42)

    def test___get__has_extra_params_defined(self) -> None:
        node = builder.extract_node("""
        def test(self): return 42
        test.__get__
        """)
        inferred = next(node.infer())
        self.assertIsInstance(inferred, astroid.BoundMethod)
        args = inferred.args.args
        self.assertEqual(len(args), 2)
        self.assertEqual([arg.name for arg in args], ["self", "type"])

    def test___get___signature_does_not_depend_on_the_function(self) -> None:
        """The parameters are those of ``__get__``, and *type* is optional.

        Regression test for https://github.com/pylint-dev/pylint/issues/7736
        """
        ast_nodes = builder.extract_node("""
        def no_argument(): return 42
        def several(self, a, /, b, *args, c, **kwargs): return b
        class A:
            def method(self, a): return a
        no_argument.__get__ #@
        several.__get__ #@
        A.method.__get__ #@
        A().method.__get__ #@
        """)
        for node in ast_nodes:
            with self.subTest(node=node.as_string()):
                [inferred] = node.inferred()
                assert isinstance(inferred, astroid.BoundMethod)
                assert inferred.name == "__get__"
                assert inferred.implicit_parameters() == 0
                arguments = inferred.args
                assert [arg.name for arg in arguments.arguments] == ["self", "type"]
                assert arguments.default_value("type").value is None

    def test__get__and_positional_only_args(self):
        node = builder.extract_node("""
        def test(self, a, b, /, c): return a + b + c
        test.__get__(test)(1, 2, 3)
        """)
        inferred = next(node.infer())
        assert inferred is util.Uninferable

    @pytest.mark.xfail(reason="Descriptors cannot infer what self is")
    def test_descriptor_not_inferrring_self(self):
        # We can't infer __get__(X, Y)() when the bounded function
        # uses self, because of the tree's parent not being propagating good enough.
        result = builder.extract_node("""
        class A(object):
            x = 42
        def test(self): return self.x
        f = test.__get__(A(), A)
        f() #@
        """)
        result = next(result.infer())
        self.assertIsInstance(result, nodes.Const)
        self.assertEqual(result.value, 42)

    def test_descriptors_binding_invalid(self) -> None:
        ast_nodes = builder.extract_node("""
        class A: pass
        def test(self): return 42
        test.__get__()() #@
        test.__get__(2, 3, 4) #@
        """)
        for node in ast_nodes:
            with self.assertRaises(InferenceError):
                next(node.infer())

    def test_descriptor_error_regression(self) -> None:
        """Make sure the following code does node cause an exception."""
        node = builder.extract_node("""
        class MyClass:
            text = "MyText"

            def mymethod1(self):
                return self.text

            def mymethod2(self):
                return self.mymethod1.__get__(self, MyClass)


        cl = MyClass().mymethod2()()
        cl #@
        """)
        assert isinstance(node, nodes.NodeNG)
        [const] = node.inferred()
        assert const.value == "MyText"

    def test_function_model(self) -> None:
        ast_nodes = builder.extract_node(
            '''
        def func(a=1, b=2):
            """test"""
        func.__name__ #@
        func.__doc__ #@
        func.__qualname__ #@
        func.__module__  #@
        func.__defaults__ #@
        func.__dict__ #@
        func.__globals__ #@
        func.__code__ #@
        func.__closure__ #@
        func.__init__ #@
        func.__new__ #@

        func.__subclasshook__ #@
        func.__str__ #@
        func.__sizeof__ #@
        func.__repr__ #@
        func.__reduce__ #@

        func.__reduce_ex__ #@
        func.__lt__ #@
        func.__le__ #@
        func.__eq__ #@
        func.__ne__ #@
        func.__ge__ #@
        func.__gt__ #@
        func.__format__ #@
        func.__delattr__ #@
        func.__getattribute__ #@
        func.__hash__ #@
        func.__dir__ #@
        func.__class__ #@

        func.__setattr__ #@
        func.__builtins__ #@
        func.__getstate__ #@
        func.__init_subclass__ #@
        func.__type_params__ #@
        ''',
            module_name="fake_module",
        )
        assert isinstance(ast_nodes, list)
        name = next(ast_nodes[0].infer())
        self.assertIsInstance(name, nodes.Const)
        self.assertEqual(name.value, "func")

        doc = next(ast_nodes[1].infer())
        self.assertIsInstance(doc, nodes.Const)
        self.assertEqual(doc.value, "test")

        qualname = next(ast_nodes[2].infer())
        self.assertIsInstance(qualname, nodes.Const)
        self.assertEqual(qualname.value, "fake_module.func")

        module = next(ast_nodes[3].infer())
        self.assertIsInstance(module, nodes.Const)
        self.assertEqual(module.value, "fake_module")

        defaults = next(ast_nodes[4].infer())
        self.assertIsInstance(defaults, nodes.Tuple)
        self.assertEqual([default.value for default in defaults.elts], [1, 2])

        dict_ = next(ast_nodes[5].infer())
        self.assertIsInstance(dict_, nodes.Dict)

        globals_ = next(ast_nodes[6].infer())
        self.assertIsInstance(globals_, nodes.Dict)

        for ast_node in ast_nodes[7:9]:
            self.assertIs(next(ast_node.infer()), astroid.Uninferable)

        init_ = next(ast_nodes[9].infer())
        assert isinstance(init_, bases.BoundMethod)
        init_result = next(
            init_.infer_call_result(
                nodes.Call(
                    parent=None,
                    lineno=None,
                    col_offset=None,
                    end_lineno=None,
                    end_col_offset=None,
                )
            )
        )
        assert isinstance(init_result, nodes.Const)
        assert init_result.value is None

        new_ = next(ast_nodes[10].infer())
        assert isinstance(new_, bases.BoundMethod)

        # Remaining attributes return Uninferable.
        for ast_node in ast_nodes[11:34]:
            inferred = next(ast_node.infer())
            assert inferred is util.Uninferable

    def test_empty_return_annotation(self) -> None:
        ast_node = builder.extract_node("""
        def test(): pass
        test.__annotations__
        """)
        annotations = next(ast_node.infer())
        self.assertIsInstance(annotations, nodes.Dict)
        self.assertEqual(len(annotations.items), 0)

    def test_builtin_dunder_init_does_not_crash_when_accessing_annotations(
        self,
    ) -> None:
        ast_node = builder.extract_node("""
        class Class:
            @classmethod
            def class_method(cls):
                cls.__init__.__annotations__ #@
        """)
        inferred = next(ast_node.infer())
        self.assertIsInstance(inferred, nodes.Dict)
        self.assertEqual(len(inferred.items), 0)

    def test_annotations_kwdefaults(self) -> None:
        ast_node = builder.extract_node("""
        def test(a: 1, *args: 2, f:4='lala', **kwarg:3)->2: pass
        test.__annotations__ #@
        test.__kwdefaults__ #@
        """)
        annotations = next(ast_node[0].infer())
        self.assertIsInstance(annotations, nodes.Dict)
        self.assertIsInstance(annotations.getitem(nodes.Const("return")), nodes.Const)
        self.assertEqual(annotations.getitem(nodes.Const("return")).value, 2)
        self.assertIsInstance(annotations.getitem(nodes.Const("a")), nodes.Const)
        self.assertEqual(annotations.getitem(nodes.Const("a")).value, 1)
        self.assertEqual(annotations.getitem(nodes.Const("args")).value, 2)
        self.assertEqual(annotations.getitem(nodes.Const("kwarg")).value, 3)

        self.assertEqual(annotations.getitem(nodes.Const("f")).value, 4)

        kwdefaults = next(ast_node[1].infer())
        self.assertIsInstance(kwdefaults, nodes.Dict)
        # self.assertEqual(kwdefaults.getitem('f').value, 'lala')

    def test_annotation_positional_only(self):
        ast_node = builder.extract_node("""
        def test(a: 1, b: 2, /, c: 3): pass
        test.__annotations__ #@
        """)
        annotations = next(ast_node.infer())
        self.assertIsInstance(annotations, nodes.Dict)

        self.assertIsInstance(annotations.getitem(nodes.Const("a")), nodes.Const)
        self.assertEqual(annotations.getitem(nodes.Const("a")).value, 1)
        self.assertEqual(annotations.getitem(nodes.Const("b")).value, 2)
        self.assertEqual(annotations.getitem(nodes.Const("c")).value, 3)

    def test_is_not_lambda(self):
        ast_node = builder.extract_node("def func(): pass")
        self.assertIs(ast_node.is_lambda, False)

    def test_lambda_doc(self) -> None:
        """A lambda has no docstring, so its ``__doc__`` is None."""
        ast_node = builder.extract_node("lambda: 42")
        [doc] = ast_node.getattr("__doc__")
        self.assertIsInstance(doc, nodes.Const)
        self.assertIsNone(doc.value)

    def test_lambda_annotations(self) -> None:
        """A lambda cannot annotate its return, so ``__annotations__`` is empty."""
        ast_node = builder.extract_node("lambda arg: arg")
        [annotations] = ast_node.getattr("__annotations__")
        self.assertIsInstance(annotations, nodes.Dict)
        self.assertEqual(annotations.items, [])


class TestContextManagerModel:
    def test_model(self) -> None:
        """We use a generator to test this model."""
        ast_nodes = builder.extract_node("""
        def test():
           "a"
           yield

        gen = test()
        gen.__enter__ #@
        gen.__exit__ #@
        """)
        assert isinstance(ast_nodes, list)

        enter = next(ast_nodes[0].infer())
        assert isinstance(enter, astroid.BoundMethod)
        # Test that the method is correctly bound
        assert isinstance(enter.bound, bases.Generator)
        assert enter.bound._proxied.qname() == "builtins.generator"
        # Test that the FunctionDef accepts no arguments except self
        # NOTE: This probably shouldn't be double proxied, but this is a
        # quirck of the current model implementations.
        assert isinstance(enter._proxied._proxied, nodes.FunctionDef)
        assert len(enter._proxied._proxied.args.args) == 1
        assert enter._proxied._proxied.args.args[0].name == "self"

        exit_node = next(ast_nodes[1].infer())
        assert isinstance(exit_node, astroid.BoundMethod)
        # Test that the FunctionDef accepts the arguments as defined in the ObjectModel
        assert isinstance(exit_node._proxied._proxied, nodes.FunctionDef)
        assert len(exit_node._proxied._proxied.args.args) == 4
        assert exit_node._proxied._proxied.args.args[0].name == "self"
        assert exit_node._proxied._proxied.args.args[1].name == "exc_type"
        assert exit_node._proxied._proxied.args.args[2].name == "exc_value"
        assert exit_node._proxied._proxied.args.args[3].name == "traceback"


class GeneratorModelTest(unittest.TestCase):
    def test_model(self) -> None:
        ast_nodes = builder.extract_node("""
        def test():
           "a"
           yield

        gen = test()
        gen.__name__ #@
        gen.__doc__ #@
        gen.gi_code #@
        gen.gi_frame #@
        gen.send #@
        gen.__enter__ #@
        gen.__exit__ #@
        """)
        assert isinstance(ast_nodes, list)
        name = next(ast_nodes[0].infer())
        self.assertEqual(name.value, "test")

        doc = next(ast_nodes[1].infer())
        self.assertEqual(doc.value, "a")

        # ``gi_code`` and ``gi_frame`` are data descriptors, so they resolve but
        # the values they return are not statically known.
        gi_code = next(ast_nodes[2].infer())
        self.assertIs(gi_code, util.Uninferable)

        gi_frame = next(ast_nodes[3].infer())
        self.assertIs(gi_frame, util.Uninferable)

        send = next(ast_nodes[4].infer())
        self.assertIsInstance(send, astroid.BoundMethod)

        enter = next(ast_nodes[5].infer())
        assert isinstance(enter, astroid.BoundMethod)

        exit_node = next(ast_nodes[6].infer())
        assert isinstance(exit_node, astroid.BoundMethod)


@pytest.mark.parametrize("func_def", ["def", "async def"])
def test_generator_has_no_descriptor_get(func_def: str) -> None:
    node = builder.extract_node(f"""
    {func_def} func():
        yield
    func() #@
    """)
    generator = next(node.infer())
    assert isinstance(generator, bases.Generator)
    with pytest.raises(AttributeInferenceError):
        generator.getattr("__get__")
    with pytest.raises(InferenceError):
        list(generator.igetattr("__get__"))


class ExceptionModelTest(unittest.TestCase):
    @staticmethod
    def test_valueerror_py3() -> None:
        ast_nodes = builder.extract_node("""
        try:
            x[42]
        except ValueError as err:
           err.args #@
           err.__traceback__ #@

           err.message #@
        """)
        assert isinstance(ast_nodes, list)
        args = next(ast_nodes[0].infer())
        assert isinstance(args, astroid.Instance)
        assert args.qname() == "builtins.tuple"
        tb = next(ast_nodes[1].infer())
        # If 'contextlib' is loaded, '__traceback__' could be set inside
        # '__exit__' method in which case 'err.__traceback__' will be 'Uninferable'
        if tb is not util.Uninferable:
            assert isinstance(tb, astroid.Instance)
            assert tb.name == "traceback"

        with pytest.raises(InferenceError):
            next(ast_nodes[2].infer())

    @staticmethod
    def test_traceback_from_the_model() -> None:
        """The model gives a traceback, whatever other modules assigned to it."""
        error = next(builder.extract_node("ValueError()").infer())
        assert isinstance(error, astroid.Instance)
        traceback = error.special_attributes.lookup("__traceback__")
        assert isinstance(traceback, astroid.Instance)
        assert traceback.name == "traceback"

    def test_syntax_error(self) -> None:
        ast_node = builder.extract_node("""
        try:
            x[42]
        except SyntaxError as err:
           err.text #@
        """)
        inferred = next(ast_node.infer())
        assert isinstance(inferred, nodes.Const)

    @unittest.skipIf(HAS_SIX, "This test fails if the six library is installed")
    def test_oserror(self) -> None:
        ast_nodes = builder.extract_node("""
        try:
            raise OSError("a")
        except OSError as err:
           err.filename #@
           err.filename2 #@
           err.errno #@
        """)
        expected_values = ["", "", 0]
        for node, value in zip(ast_nodes, expected_values):
            inferred = next(node.infer())
            assert isinstance(inferred, nodes.Const)
            assert inferred.value == value

    @staticmethod
    def test_traceback_frame_attribute() -> None:
        """The frame a traceback exposes is a data descriptor, so its value is
        unknown rather than a class named after the attribute.

        Closes https://github.com/pylint-dev/pylint/issues/11218
        """
        node = builder.extract_node("""
        try:
            raise ValueError("a")
        except ValueError as err:
            err.__traceback__.tb_frame.f_locals #@
        """)
        assert node.inferred() == [util.Uninferable]

    def test_unicodedecodeerror(self) -> None:
        code = """
        try:
            raise UnicodeDecodeError("utf-8", b"blob", 0, 1, "reason")
        except UnicodeDecodeError as error:
            error.object #@
        """
        node = builder.extract_node(code)
        inferred = next(node.infer())
        assert isinstance(inferred, nodes.Const)
        assert inferred.value == b""

    def test_import_error(self) -> None:
        ast_nodes = builder.extract_node("""
        try:
            raise ImportError("a")
        except ImportError as err:
           err.name #@
           err.path #@
        """)
        for node in ast_nodes:
            inferred = next(node.infer())
            assert isinstance(inferred, nodes.Const)
            assert inferred.value == ""

    def test_exception_instance_correctly_instantiated(self) -> None:
        ast_node = builder.extract_node("""
        try:
            raise ImportError("a")
        except ImportError as err:
           err #@
        """)
        inferred = next(ast_node.infer())
        assert isinstance(inferred, astroid.Instance)
        cls = next(inferred.igetattr("__class__"))
        assert isinstance(cls, nodes.ClassDef)


class DictObjectModelTest(unittest.TestCase):
    def test__class__(self) -> None:
        ast_node = builder.extract_node("{}.__class__")
        inferred = next(ast_node.infer())
        self.assertIsInstance(inferred, nodes.ClassDef)
        self.assertEqual(inferred.name, "dict")

    def test_attributes_inferred_as_methods(self) -> None:
        ast_nodes = builder.extract_node("""
        {}.values #@
        {}.items #@
        {}.keys #@
        """)
        for node in ast_nodes:
            inferred = next(node.infer())
            self.assertIsInstance(inferred, astroid.BoundMethod)

    def test_wrapper_objects_for_dict_methods_python3(self) -> None:
        ast_nodes = builder.extract_node("""
        {1:1, 2:3}.values() #@
        {1:1, 2:3}.keys() #@
        {1:1, 2:3}.items() #@
        """)
        assert isinstance(ast_nodes, list)
        values = next(ast_nodes[0].infer())
        self.assertIsInstance(values, objects.DictValues)
        self.assertEqual([elt.value for elt in values.elts], [1, 3])
        keys = next(ast_nodes[1].infer())
        self.assertIsInstance(keys, objects.DictKeys)
        self.assertEqual([elt.value for elt in keys.elts], [1, 2])
        items = next(ast_nodes[2].infer())
        self.assertIsInstance(items, objects.DictItems)


class TestExceptionInstanceModel:
    """Tests for ExceptionInstanceModel."""

    def test_str_argument_not_required(self) -> None:
        """Test that the first argument to an exception does not need to be a str."""
        ast_node = builder.extract_node("""
        BaseException() #@
        """)
        args = next(ast_node.infer()).getattr("args")[0]
        # BaseException doesn't have any required args, not even a string:
        # ``args`` is a tuple whose contents are not known.
        assert isinstance(args, astroid.Instance)
        assert args.qname() == "builtins.tuple"

    def test_args_unpacking_has_unknown_length(self) -> None:
        """``args`` is not a known empty tuple: unpacking it cannot be checked."""
        ast_node = builder.extract_node("""
        try:
            pass
        except ValueError as err:
            err.args #@
        """)
        args = next(ast_node.infer())
        assert isinstance(args, astroid.Instance)
        assert args.qname() == "builtins.tuple"
        assert not isinstance(args, nodes.Tuple)


@pytest.mark.parametrize("parentheses", (True, False))
def test_lru_cache(parentheses) -> None:
    ast_nodes = builder.extract_node(f"""
        import functools
        class Foo(object):
            @functools.lru_cache{"()" if parentheses else ""}
            def foo():
                pass
        f = Foo()
        f.foo.cache_clear #@
        f.foo.__wrapped__ #@
        f.foo.cache_info() #@
        """)
    assert isinstance(ast_nodes, list)
    cache_clear = next(ast_nodes[0].infer())
    assert isinstance(cache_clear, astroid.BoundMethod)
    wrapped = next(ast_nodes[1].infer())
    assert isinstance(wrapped, nodes.FunctionDef)
    assert wrapped.name == "foo"
    cache_info = next(ast_nodes[2].infer())
    assert isinstance(cache_info, astroid.Instance)


def test_class_annotations() -> None:
    """Test that the `__annotations__` attribute is available in the class scope"""
    annotations, klass_attribute = builder.extract_node("""
        class Test:
            __annotations__  #@
        Test.__annotations__  #@
        """)
    # Test that `__annotations__` attribute is available in the class scope:
    assert isinstance(annotations, nodes.Name)
    # The `__annotations__` attribute is `Uninferable`:
    assert next(annotations.infer()) is astroid.Uninferable

    # Test that we can access the class annotations:
    assert isinstance(klass_attribute, nodes.Attribute)


def test_class_annotations_typed_dict() -> None:
    """Test that we can access class annotations on various TypedDicts"""
    apple, pear = builder.extract_node("""
        from typing import TypedDict


        class Apple(TypedDict):
            a: int
            b: str


        Pear = TypedDict('OtherTypedDict', {'a': int, 'b': str})


        Apple.__annotations__  #@
        Pear.__annotations__  #@
        """)

    assert isinstance(apple, nodes.Attribute)
    assert next(apple.infer()) is astroid.Uninferable
    assert isinstance(pear, nodes.Attribute)
    assert next(pear.infer()) is astroid.Uninferable


def test_object_dunder_methods_can_be_overridden() -> None:
    """Test that ObjectModel dunders don't block class overrides."""
    # Test instance method override
    eq_result = builder.extract_node("""
        class MyClass:
            def __eq__(self, other):
                return "custom equality"

        MyClass().__eq__(None)  #@
        """)
    inferred = next(eq_result.infer())
    assert isinstance(inferred, nodes.Const)
    assert inferred.value == "custom equality"

    # Test that __eq__ on instance returns a bound method
    eq_method = builder.extract_node("""
        class MyClass:
            def __eq__(self, other):
                return True

        MyClass().__eq__  #@
        """)
    inferred = next(eq_method.infer())
    assert isinstance(inferred, astroid.BoundMethod)

    # Test other commonly overridden dunders
    for dunder, return_val in (
        ("__ne__", "not equal"),
        ("__lt__", "less than"),
        ("__le__", "less or equal"),
        ("__gt__", "greater than"),
        ("__ge__", "greater or equal"),
        ("__str__", "string repr"),
        ("__repr__", "repr"),
        ("__hash__", 42),
    ):
        node = builder.extract_node(f"""
            class MyClass:
                def {dunder}(self, *args):
                    return {return_val!r}

            MyClass().{dunder}()  #@
            """)
        inferred = next(node.infer())
        assert isinstance(inferred, nodes.Const), f"{dunder} failed to infer correctly"
        assert inferred.value == return_val, f"{dunder} returned wrong value"


def test_unoverridden_object_dunders_return_uninferable() -> None:
    """Test that un-overridden object dunders return Uninferable when called."""
    for dunder in (
        "__eq__",
        "__hash__",
        "__lt__",
        "__le__",
        "__gt__",
        "__ge__",
        "__ne__",
    ):
        node = builder.extract_node(f"""
            class MyClass:
                pass

            MyClass().{dunder}(None) if "{dunder}" != "__hash__" else MyClass().{dunder}()  #@
            """)
        result = next(node.infer())
        assert result is util.Uninferable


def test_all_object_dunders_accessible() -> None:
    """Test that object dunders are accessible on classes and instances."""
    # Use actual dunders from object in the current Python version
    object_dunders = [attr for attr in dir(object) if attr.startswith("__")]

    cls, instance = builder.extract_node("""
        class MyClass:
            pass

        MyClass  #@
        MyClass()  #@
        """)
    cls = next(cls.infer())
    instance = next(instance.infer())

    for dunder in object_dunders:
        assert cls.getattr(dunder)
        assert instance.getattr(dunder)


def test_hash_none_for_unhashable_builtins() -> None:
    """Test that unhashable builtin types have __hash__ = None."""
    for type_name in ("list", "dict", "set"):
        node = builder.extract_node(f"{type_name}  #@")
        cls = next(node.infer())
        hash_attr = cls.getattr("__hash__")[0]
        assert isinstance(hash_attr, nodes.Const)
        assert hash_attr.value is None


def test_unbound_method_object_dunders_return_uninferable() -> None:
    """Test that ObjectModel-only dunders on unbound methods return Uninferable."""
    node = builder.extract_node("""
    class A:
        def test(self): pass
    A.test  #@
    """)
    unbound = next(node.infer())
    assert isinstance(unbound, bases.UnboundMethod)

    for dunder in (
        "__eq__",
        "__ne__",
        "__lt__",
        "__le__",
        "__gt__",
        "__ge__",
        "__repr__",
        "__str__",
        "__hash__",
    ):
        inferred = next(unbound.igetattr(dunder))
        assert inferred is util.Uninferable, f"{dunder} should be Uninferable"

        attrs = unbound.getattr(dunder)
        assert attrs, f"{dunder} getattr should return results"


def test_super_special_attributes_fallback() -> None:
    """Test that super() special attributes use the fallback path correctly."""
    doc_node = builder.extract_node("""
    class Base:
        def method(self):
            return super().__doc__
    Base().method()  #@
    """)
    doc_inferred = next(doc_node.infer())
    assert doc_inferred is util.Uninferable

    thisclass_node = builder.extract_node("""
    class Base:
        def method(self):
            return super().__thisclass__
    Base().method()  #@
    """)
    thisclass_inferred = next(thisclass_node.infer())
    assert isinstance(thisclass_inferred, nodes.ClassDef)
    assert thisclass_inferred.name == "Base"


@pytest.mark.parametrize(
    "attr",
    [
        "__get__",
        "__defaults__",
        "__annotations__",
        "__dict__",
        "__globals__",
        "__kwdefaults__",
    ],
)
def test_builtin_func_no_descriptor_attrs(attr: str) -> None:
    """Test builtin functions lack descriptor protocol attributes."""
    node = builder.extract_node(f"eval.{attr}")
    with pytest.raises(InferenceError):
        next(node.infer())


def test_getattr_on_property_fset_with_annassign_does_not_crash() -> None:
    """Test that getattr on property fset doesn't crash with AnnAssign."""
    node = builder.extract_node("""
    from typing import TypeVar, Generic

    T = TypeVar('T')

    class Base:
        _x: object
        @property
        def x(self):
            return self._x
        @x.setter
        def x(self, val):
            self._x = val

    class Child(Base, Generic[T]):
        _x: T
        @property
        def x(self) -> T:
            return self._x
        @x.setter
        def x(self, val):
            getattr(Base.x, "fset", None)  #@
    """)
    next(node.infer())
