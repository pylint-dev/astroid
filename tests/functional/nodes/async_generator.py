async def a_iter(n):
    for i in range(1, n + 1):
        yield i
        await asyncio.sleep(1)
# +3: inferred: AsyncGenerator(name='async_generator', parent=AsyncFunctionDef(name='a_iter'))
# +2: inferred.getattr(__aiter__): [BoundMethod(name='__aiter__', parent=ClassDef(name='async_generator'))]
# +1: inferred.getattr(__anext__): [BoundMethod(name='__anext__', parent=ClassDef(name='async_generator'))]
a_iter(2)  # inferred.display_type(): 'AsyncGenerator'
