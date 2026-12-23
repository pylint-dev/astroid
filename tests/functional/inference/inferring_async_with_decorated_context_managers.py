import contextlib


@contextlib.asynccontextmanager
async def async_fruit():
    yield "apple"


@contextlib.contextmanager
def sync_fruit():
    yield "banana"


async def main():
    async with async_fruit() as fruit:
        fruit  # inferred: Const(value='apple')
    async with sync_fruit() as fruit:
        fruit  # inferred: util.Uninferable
    with async_fruit() as fruit:
        fruit  # inferred: util.Uninferable
