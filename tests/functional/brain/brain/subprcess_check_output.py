import subprocess

subprocess.check_output(['echo', 'hello']);  # inferred: [Const(value=''), Const(value=b'')]
