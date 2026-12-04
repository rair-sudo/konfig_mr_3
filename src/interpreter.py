"""Командная строка интерпретатора и выгрузка памяти УВМ."""

import argparse
import csv
import re
import sys
from pathlib import Path
from typing import Sequence

from src.codec import decode_program
from src.vm import MEMORY_SIZE, VirtualMachine

MIN_ADDRESS = 0


class InterpreterError(ValueError):
    """Ошибка параметров или двоичной программы."""


def parse_decimal(text: str) -> int:
    """Разобрать десятичное целое число из аргумента командной строки."""
    if re.fullmatch(r"[+-]?[0-9]+", text) is None:
        raise argparse.ArgumentTypeError("ожидается десятичное целое число")
    return int(text, 10)


def parse_arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Получить пути программы и дампа, а также включительный диапазон."""
    parser = argparse.ArgumentParser(description="Интерпретатор УВМ")
    parser.add_argument("program", type=Path, help="файл двоичной программы")
    parser.add_argument("output", type=Path, help="файл дампа памяти CSV")
    parser.add_argument("start", type=parse_decimal, help="начальный адрес")
    parser.add_argument("end", type=parse_decimal, help="конечный адрес")
    return parser.parse_args(argv)


def validate_range(start: int, end: int) -> None:
    """Проверить границы включительного диапазона памяти."""
    if not MIN_ADDRESS <= start <= end < MEMORY_SIZE:
        raise InterpreterError(
            f"Диапазон должен удовлетворять 0 <= START <= END < {MEMORY_SIZE}"
        )


def same_file(program_path: Path, output_path: Path) -> bool:
    """Распознать совпадающие пути, символьные и жёсткие ссылки."""
    if program_path.resolve() == output_path.resolve():
        return True
    try:
        return program_path.samefile(output_path)
    except FileNotFoundError:
        return False


def decode_file(program_path: Path) -> list:
    """Прочитать двоичный файл и преобразовать ошибки декодирования."""
    bytecode = program_path.read_bytes()
    try:
        return decode_program(bytecode)
    except ValueError as error:
        detail = str(error) or type(error).__name__
        raise InterpreterError(f"Некорректный байткод: {detail}") from error


def write_dump(
    output_path: Path, memory: list[int], start: int, end: int
) -> None:
    """Создать родительский каталог и записать выбранные ячейки в CSV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(("address", "value"))
        for address in range(start, end + 1):
            writer.writerow((address, memory[address]))


def run(program_path: Path, output_path: Path, start: int, end: int) -> None:
    """Декодировать, исполнить программу и сохранить диапазон памяти."""
    validate_range(start, end)
    if same_file(program_path, output_path):
        raise InterpreterError("Файлы программы и дампа должны различаться")
    program = decode_file(program_path)
    machine = VirtualMachine()
    machine.execute(program)
    write_dump(output_path, machine.memory, start, end)


def main(argv: Sequence[str] | None = None) -> int:
    """Запустить интерпретатор; сообщить об ожидаемой ошибке в stderr."""
    args = parse_arguments(argv)
    try:
        run(args.program, args.output, args.start, args.end)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
