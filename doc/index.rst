.. Astroid documentation main file, created by
   sphinx-quickstart on Wed Jun 26 15:00:40 2013.
   You can adapt this file completely to your liking, but it should at least
   contain the root `toctree` directive.

.. Please see the documentation for the Sphinx Python domain :
   http://sphinx-doc.org/domains.html#the-python-domain
   and the autodoc extension
   http://sphinx-doc.org/ext/autodoc.html


Welcome to astroid's documentation!
===================================

**astroid** is a library for AST parsing, static analysis and inference,
currently powering most of **pylint** capabilities.

It offers support for parsing Python source code into ASTs, similar to how
the builtin **ast** module works. On top of that, it can partially infer various
Python constructs, as seen in the following example::

   from astroid import parse
   module = parse('''
   def func(first, second):
       return first + second

   arg_1 = 2
   arg_2 = 3
   func(arg_1, arg_2)
   ''')
   >>> module.body[-1]
   <Expr l.3 at 0x...>
   >>> inferred = next(module.body[-1].value.infer())
   >>> inferred
   <Const.int l.None at 0x...>
   >>> inferred.value
   5


**astroid** also allows the user to write various inference transforms for
enhancing its Python understanding, helping as well **pylint** in the process
of figuring out the dynamic nature of Python.

Support
-------

You can support the maintainers of astroid with `GitHub Sponsors`_, using the
"Sponsor" button of the `astroid repository`_.

.. _GitHub Sponsors: https://github.com/sponsors
.. _`astroid repository`: https://github.com/pylint-dev/astroid

Security
--------

To report a security vulnerability, please use `GitHub's private vulnerability reporting`_.

.. _`GitHub's private vulnerability reporting`: https://github.com/pylint-dev/astroid/security/advisories/new



.. toctree::
   :maxdepth: 2
   :hidden:

   inference

   extending

   api/index

   whatsnew/index

.. toctree::
   :hidden:
   :caption: Indices

   genindex

   modindex
