# Regression test for pylint-dev/pylint#11491.
#
# Inferring ``Class.__bases__`` must return a Tuple parented to the class so
# callers can safely use ``.root()`` (e.g. pylint's stdlib checker).
class C:
    pass
# +1: inferred.root(): Module(name='class_bases_has_module_root')
C.__bases__  # inferred: Tuple(elts=[ClassDef(name='object')], parent=ClassDef(name='C'))
