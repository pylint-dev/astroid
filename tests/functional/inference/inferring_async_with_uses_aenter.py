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
        stack  # inferred: Instance(contextlib.AsyncExitStack)
        stack.enter_async_context  # inferred: BoundMethod(contextlib.AsyncExitStack.enter_async_context)
    async with Both() as both:
        both  # inferred: Const('async')
    with Both() as sync_both:
        sync_both  # inferred: Const(1)
