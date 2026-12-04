"""Безопасный демонстрационный запуск ассемблера и интерпретатора."""

import sys
from pathlib import Path

from . import assembler, interpreter


def run_demo(source: Path, binary: Path, dump: Path) -> None:
    """Проверить все пути до записи, выполнить программу и вывести дамп."""
    pairs = (
        ("Исходный CSV", source, "бинарный файл", binary),
        ("Исходный CSV", source, "дамп", dump),
        ("Бинарный файл", binary, "дамп", dump),
    )
    for first_name, first, second_name, second in pairs:
        if interpreter.same_file(first, second):
            raise ValueError(
                f"{first_name} и {second_name} совпадают: {first} и {second}"
            )
    assembler.assemble(source, binary, True)
    interpreter.run(binary, dump, 100, 106)
    print(dump.read_text(encoding="utf-8"), end="")


def main() -> int:
    """Запустить стандартный пример и сообщить об ожидаемых ошибках."""
    try:
        run_demo(
            Path("examples/vector1.csv"),
            Path("output/program.bin"),
            Path("output/dump.csv"),
        )
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
