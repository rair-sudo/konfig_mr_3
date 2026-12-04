"""Ассемблирование CSV-программ УВМ в двоичный формат."""

import argparse
import sys
from pathlib import Path

from .codec import encode_program
from .language import INSTRUCTION_BYTES, parse_source


def check_output_path(source: Path, output: Path) -> None:
    """Запретить запись в исходный файл, включая жёсткие ссылки."""
    if source.resolve() == output.resolve():
        raise ValueError("входной и выходной файлы совпадают")
    if output.exists() and source.samefile(output):
        raise ValueError("входной и выходной файлы совпадают")


def print_bytes(data: bytes) -> None:
    """Напечатать каждую команду отдельной строкой шестнадцатеричных байтов."""
    for offset in range(0, len(data), INSTRUCTION_BYTES):
        instruction = data[offset:offset + INSTRUCTION_BYTES]
        print(", ".join(f"0x{byte:02X}" for byte in instruction))


def assemble(source: Path, output: Path, test: bool) -> None:
    """Прочитать и записать программу, затем сообщить размер и байты."""
    check_output_path(source, output)
    instructions = parse_source(source)
    data = encode_program(instructions)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    print(f"Размер двоичного файла: {len(data)} байт")
    if test:
        print_bytes(data)


def main() -> int:
    """Обработать параметры командной строки и ошибки ассемблирования."""
    parser = argparse.ArgumentParser(description="Ассемблер УВМ: этап 2")
    parser.add_argument("source", type=Path, help="исходная программа CSV")
    parser.add_argument("output", type=Path, help="выходной двоичный файл")
    parser.add_argument("--test", action="store_true", help="вывести байты")
    args = parser.parse_args()
    try:
        assemble(args.source, args.output, args.test)
    except (OSError, UnicodeError, ValueError, RuntimeError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
