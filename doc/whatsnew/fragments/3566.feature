Add a brain for ``inspect`` so that its ``CO_*`` code flags, which it creates in a
loop over ``dis.COMPILER_FLAG_NAMES``, are inferred instead of raising ``no-member``.

Refs #3566
