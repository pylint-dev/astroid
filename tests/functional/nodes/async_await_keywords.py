async def func():  # match: AsyncFunctionDef(col_offset=0, lineno=1)
    async for i in range(10):  # match: AsyncFor(col_offset=4, lineno=2)
        f = __(await i)  # match: Await(col_offset=15, lineno=3, value=Name(name='i'))
    async with test():  # match: AsyncWith(col_offset=4, lineno=4)
        pass
    async for i                     in range(10):  # match: AsyncFor(col_offset=4, lineno=6)
        pass
    async with test(),                     test2():  # match: AsyncWith(col_offset=4, lineno=8)
        pass
