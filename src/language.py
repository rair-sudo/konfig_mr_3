"""CSV-язык и промежуточное представление команд УВМ."""

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


CSV_HEADER = ("command", "B", "C", "D", "E")
FIELD_NAMES = ("B", "C", "D", "E")
INSTRUCTION_BYTES = 7
OPCODE_BITS = 4
MIN_FIELD_VALUE = 0
OPCODES = {"load": 14, "read": 3, "write": 6, "max": 12}
FIELD_WIDTHS = {
    "load": (14, 26),
    "read": (10, 14, 14),
    "write": (14, 14, 10),
    "max": (10, 14, 14, 14),
}


@dataclass
class Instruction:
    """Команда с мнемоникой и операндами B, C, D, E по порядку."""

    name: str
    operands: tuple[int, ...]


def validate_instruction(instruction: Instruction) -> None:
    """Проверить команду, созданную программно, до её кодирования."""
    if not isinstance(instruction, Instruction):
        raise ValueError("ожидался объект Instruction")
    if type(instruction.name) is not str:
        raise ValueError("имя команды должно быть строкой")
    if instruction.name not in FIELD_WIDTHS:
        raise ValueError(f"неизвестная команда {instruction.name!r}")
    widths = FIELD_WIDTHS[instruction.name]
    if type(instruction.operands) is not tuple:
        raise ValueError("операнды должны быть кортежем")
    if len(instruction.operands) != len(widths):
        raise ValueError(f"неверное число операндов команды {instruction.name}")
    for field, value, width in zip(FIELD_NAMES, instruction.operands, widths):
        maximum = (1 << width) - 1
        if type(value) is not int or not MIN_FIELD_VALUE <= value <= maximum:
            raise ValueError(f"поле {field}: ожидается целое от 0 до {maximum}")


def parse_operand(value: str, field: str, width: int, line: int) -> int:
    """Прочитать десятичное поле и проверить его разрядность."""
    if re.fullmatch(r"[0-9]+", value) is None:
        raise ValueError(f"строка {line}: поле {field}: нужно целое без знака")
    normalized = value.lstrip("0") or "0"
    maximum = str((1 << width) - 1)
    if len(normalized) > len(maximum) or (
        len(normalized) == len(maximum) and normalized > maximum
    ):
        raise ValueError(f"строка {line}: поле {field}: максимум {maximum}")
    return int(normalized)


def parse_row(row: list[str], line: int) -> Instruction:
    """Проверить одну строку CSV и создать команду."""
    if len(row) != len(CSV_HEADER):
        raise ValueError(f"строка {line}: нужно ровно 5 столбцов")
    name = row[0]
    if name not in FIELD_WIDTHS:
        raise ValueError(f"строка {line}: неизвестная команда {name!r}")
    widths = FIELD_WIDTHS[name]
    values = row[1:]
    for field, value in zip(FIELD_NAMES[len(widths):], values[len(widths):]):
        if value:
            raise ValueError(f"строка {line}: поле {field} должно быть пустым")
    operands = tuple(
        parse_operand(value, field, width, line)
        for value, field, width in zip(values, FIELD_NAMES, widths)
    )
    return Instruction(name, operands)


def capture_lines(source, consumed: list[str]) -> Iterator[str]:
    """Запомнить физические строки, прочитанные CSV-парсером."""
    for line in source:
        consumed.append(line)
        yield line


def nonempty_rows(source) -> Iterator[tuple[int, list[str]]]:
    """Перечислить непустые строки CSV с номерами их начала."""
    consumed: list[str] = []
    reader = csv.reader(capture_lines(source, consumed), strict=True)
    previous_line = 0
    while True:
        line = previous_line + 1
        try:
            row = next(reader)
        except StopIteration:
            return
        except csv.Error as error:
            raise ValueError(f"строка {reader.line_num}: ошибка CSV: {error}")
        previous_line = reader.line_num
        blank = not "".join(consumed).strip()
        consumed.clear()
        if blank:
            continue
        yield line, row


def parse_source(path: Path) -> list[Instruction]:
    """Прочитать UTF-8 CSV с необязательным BOM в список команд."""
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = nonempty_rows(source)
        header = next(rows, None)
        if header is None:
            raise ValueError("строка 1: отсутствует заголовок command,B,C,D,E")
        line, fields = header
        if tuple(fields) != CSV_HEADER:
            message = f"строка {line}: ожидается заголовок command,B,C,D,E"
            raise ValueError(message)
        return [parse_row(row, number) for number, row in rows]
