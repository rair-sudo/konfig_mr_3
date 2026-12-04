"""Сквозные проверки ассемблера и интерпретатора."""

import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
VECTOR_START = 100
VECTOR_END = 106
THRESHOLD = 208
EXAMPLE_NUMBERS = (1, 2, 3)
EXPECTED_BYTES = bytes.fromhex(
    "ee 32 38 02 00 00 00 "
    "d3 10 d7 00 24 00 00 "
    "d6 1f 6c 04 ed 00 00 "
    "9c d1 19 30 2f a0 00"
)


def utf8_name(name):
    """Передать UTF-8 имя файла и при ASCII-кодировке файловой системы."""
    if sys.getfilesystemencoding() == "ascii":
        return os.fsdecode(name.encode("utf-8"))
    return name


def run_module(module, *arguments):
    """Запускает модуль проекта в отдельном процессе."""
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", module, *map(str, arguments)],
        cwd=PROJECT, capture_output=True, text=True, encoding="utf-8",
        env=environment, timeout=20,
    )


def expected_vector(source):
    """Вычисляет ожидаемые значения независимо от реализации УВМ."""
    values = {}
    with source.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["command"] != "load":
                continue
            address = int(row["B"])
            if VECTOR_START <= address <= VECTOR_END:
                values[address] = int(row["C"])
    return [max(values[address], THRESHOLD)
            for address in range(VECTOR_START, VECTOR_END + 1)]


class EndToEndTests(unittest.TestCase):
    """Проверяет публичные интерфейсы в чистых временных каталогах."""

    @patch.dict(os.environ, {"PYTHONIOENCODING": "cp1251"})
    def test_specification_bytes(self):
        """Двоичный файл совпадает с четырьмя тестами спецификации."""
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / utf8_name("код.bin")
            result = run_module("src.assembler", PROJECT / "examples/spec.csv",
                                target, "--test")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(target.read_bytes(), EXPECTED_BYTES)
            for value in ("0XEE", "0XD3", "0XD6", "0X9C"):
                self.assertIn(value, result.stdout.upper())

    def test_vector_examples_through_cli(self):
        """Три исходных CSV дают требуемые значения в дампе памяти."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / utf8_name("папка с пробелом")
            for number in EXAMPLE_NUMBERS:
                with self.subTest(example=number):
                    source = PROJECT / f"examples/vector{number}.csv"
                    code = path / f"program{number}.bin"
                    dump = path / f"dump{number}.csv"
                    assembled = run_module("src.assembler", source, code)
                    self.assertEqual(assembled.returncode, 0, assembled.stderr)
                    executed = run_module("src.interpreter", code, dump,
                                          VECTOR_START, VECTOR_END)
                    self.assertEqual(executed.returncode, 0, executed.stderr)
                    with dump.open(encoding="utf-8-sig", newline="") as stream:
                        rows = list(csv.DictReader(stream))
                    addresses = [int(row["address"]) for row in rows]
                    values = [int(row["value"]) for row in rows]
                    self.assertEqual(addresses, list(range(
                        VECTOR_START, VECTOR_END + 1)))
                    self.assertEqual(values, expected_vector(source))

    def test_invalid_binary_does_not_create_dump(self):
        """Повреждённый байткод не создаёт файл результата."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "broken.bin"
            target = Path(directory) / "dump.csv"
            source.write_bytes(b"\x0e\x00")
            result = run_module("src.interpreter", source, target, 0, 2)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
