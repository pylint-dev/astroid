# A classmethod accessed on its class proxies the function directly.
#
# Reported in https://github.com/pylint-dev/pylint/issues/11198, where
# ``getattr()`` on ``__func__`` aborted the whole pylint run.
class A:
    @classmethod
    def test(cls): pass
A.test.__func__  # inferred: FunctionDef(name='test', parent=ClassDef(name='A'))
getattr(A.test, "__func__")  # inferred: FunctionDef(name='test', parent=ClassDef(name='A'))
A.test.__self__  # inferred: ClassDef(name='A')
