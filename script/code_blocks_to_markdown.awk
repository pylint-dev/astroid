# Licensed under the LGPL: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.en.html
# For details: https://github.com/pylint-dev/astroid/blob/main/LICENSE
# Copyright (c) https://github.com/pylint-dev/astroid/blob/main/CONTRIBUTORS.txt

# Turn the '.. code-block:: lang' directives of a changelog into markdown fenced
# code blocks for the GitHub release notes, keeping their indentation in lists.
# The code is dedented by the indentation of its first line. The block ends at
# the first non-blank line indented like the directive, blank lines are held
# back so the closing fence stays next to the code.

c && /[^ ]/ && match($0, /^ */) && RLENGTH <= i { print p "```" b; c = 0; b = "" }
c && !/[^ ]/ { b = b "\n"; next }
c == 1 { match($0, /^ */); k = RLENGTH + 1; c = 2 }
c { printf "%s", b; b = ""; print p substr($0, k); next }
match($0, /^ *\.\. code-block:: */) {
    i = index($0, ".") - 1
    p = substr($0, 1, i)
    print p "```" substr($0, RLENGTH + 1)
    c = 1
    getline  # the blank line after the directive
    next
}
{ print }
END { if (c) print p "```" }
