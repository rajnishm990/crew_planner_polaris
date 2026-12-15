import argparse
import json
from pathlib import Path

from .planner import solve


def main() -> None:
    parser = argparse.ArgumentParser(description='Plan flight duties for two crews')
    parser.add_argument('input', type=Path, help='Path to the input JSON file')
    args = parser.parse_args()
    with args.input.open(encoding='utf-8') as file:
        data = json.load(file)
    print(json.dumps(solve(data), indent=2))


if __name__ == '__main__':
    main()
