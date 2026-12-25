#!/usr/bin/env python3

from requirements_checker import check_requirements

import argparse
import asyncio

# Local component imports
from assistant import Assistant


def main():
    check_requirements()

    asyncio.run(Assistant().run_async())


if __name__ == "__main__":
    main()