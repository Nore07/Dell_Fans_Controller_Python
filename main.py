# Copyright 2026 Dell Fans Controller Python Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
"""Dell Fan Controller 入口。"""

import argparse

from dell_fan_controller.gui.main_window import run_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Dell Fan Controller")
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="启动后最小化到系统托盘（供开机自启动使用）",
    )
    args = parser.parse_args()
    run_app(start_minimized=args.minimized)


if __name__ == "__main__":
    main()
