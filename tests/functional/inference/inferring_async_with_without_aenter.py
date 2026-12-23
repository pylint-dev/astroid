class SyncOnly:
    def __enter__(self):
        return self


async def main():
    async with SyncOnly() as value:
        value  # inferred: util.Uninferable
