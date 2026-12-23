import contextlib


class Both:
    def __enter__(self):
        return 1

    async def __aenter__(self):
        return "async"

    async def __aexit__(self, *args):
        pass


async def main():
    async with contextlib.AsyncExitStack() as stack:
        stack  # inferred: Instance(name='AsyncExitStack')
        stack.enter_async_context  # inferred: BoundMethod(name='enter_async_context', parent=ClassDef(name='AsyncExitStack'))
    async with Both() as both:
        both  # inferred: Const(value='async')
    with Both() as sync_both:
        sync_both  # inferred: Const(value=1)
