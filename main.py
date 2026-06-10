import asyncio
import logging
import sys

from utils.telegram_parser import get_parser_data


async def run():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
    await get_parser_data()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except Exception as error:
        logging.error("Parser failed: %s", error)
        sys.exit(1)
