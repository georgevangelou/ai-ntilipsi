#!/usr/bin/env python3
import asyncio

from assistant import Assistant
from requirements_checker import check_requirements


def main():
    check_requirements()

    asyncio.run(Assistant().run_async())


if __name__ == "__main__":
    main()