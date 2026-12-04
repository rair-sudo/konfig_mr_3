"""Разбор программы УВМ без формирования машинного кода."""

import argparse
import sys
from pathlib import Path

from .language import FIELD_NAMES, OPCODES, Instruction, parse_source


def format_instruction(instruction: Instruction) -> str:
    """Представить код операции и операнды в порядке спецификации."""
    fields = [f"A={OPCODES[instruction.name]}"]
    fields.extend(
        f"{name}={value}"
        for name, value in zip(FIELD_NAMES, instruction.operands)
    )
    return f"{instruction.name}: " + ", ".join(fields)


def main() -> int:
    """Прочитать исходную программу; в режиме теста вывести её поля."""
    parser = argparse.ArgumentParser(description="Ассемблер УВМ: этап 1")
    parser.add_argument("source", type=Path, help="исходная программа CSV")
    parser.add_argument("output", type=Path, help="путь результата на этапе 2")
    parser.add_argument("--test", action="store_true", help="вывести поля")
    args = parser.parse_args()
    try:
        instructions = parse_source(args.source)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    if args.test:
        for instruction in instructions:
            print(format_instruction(instruction))
    return 0


if __name__ == "__main__":
    sys.exit(main())
