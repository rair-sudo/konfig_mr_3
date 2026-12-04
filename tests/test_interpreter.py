"""Интеграционные тесты запуска интерпретатора как модуля."""

import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPCODES = {"load": 14, "read": 3, "write": 6, "max": 12}
SHIFTS = {
    "load": (4, 18),
    "read": (4, 14, 28),
    "write": (4, 18, 32),
    "max": (4, 14, 28, 42),
}
INSTRUCTION_SIZE = 7


def encode(name: str, *operands: int) -> bytes:
    """Независимо собрать тестовый байткод по битовым позициям задания."""
    word = OPCODES[name]
    for value, shift in zip(operands, SHIFTS[name], strict=True):
        word |= value << shift
    return word.to_bytes(INSTRUCTION_SIZE, byteorder="little")


class InterpreterTests(unittest.TestCase):
    """Проверки процесса, формата дампа и отсутствия порчи входных файлов."""

    def setUp(self) -> None:
        """Создать временное рабочее пространство."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.program = self.directory / "program.bin"
        self.output = self.directory / "nested" / "dump.csv"

    def call_cli(
        self, start: str = "0", end: str = "0"
    ) -> subprocess.CompletedProcess:
        """Запустить CLI в отдельном процессе и собрать его вывод."""
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        command = [
            sys.executable, "-m", "src.interpreter", str(self.program),
            str(self.output), start, end,
        ]
        return subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True,
            env=environment, check=False,
        )

    def read_dump(self) -> list[dict[str, str]]:
        """Прочитать выгруженный CSV и проверить имена столбцов."""
        with self.output.open(encoding="utf-8", newline="") as source:
            reader = csv.DictReader(source)
            self.assertEqual(reader.fieldnames, ["address", "value"])
            return list(reader)

    def assert_failed(self, result: subprocess.CompletedProcess) -> None:
        """Убедиться, что ошибка описана без трассировки стека."""
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.strip())
        self.assertNotIn("Traceback", result.stderr)

    def test_independent_encoder_matches_given_vectors(self) -> None:
        """Битовая разметка тестов согласована с примерами задания."""
        self.assertEqual(
            encode("load", 814, 142), bytes.fromhex("ee 32 38 02 00 00 00")
        )
        self.assertEqual(
            encode("read", 269, 860, 576),
            bytes.fromhex("d3 10 d7 00 24 00 00"),
        )
        self.assertEqual(
            encode("write", 509, 283, 237),
            bytes.fromhex("d6 1f 6c 04 ed 00 00"),
        )
        self.assertEqual(
            encode("max", 281, 103, 755, 40),
            bytes.fromhex("9c d1 19 30 2f a0 00"),
        )

    def test_inclusive_range_and_parent_directory(self) -> None:
        """Границы включены, а отсутствующие родительские каталоги создаются."""
        self.program.write_bytes(
            encode("load", 0, 7) + encode("load", 2, 9)
        )
        result = self.call_cli("0", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read_dump(), [
            {"address": "0", "value": "7"},
            {"address": "1", "value": "0"},
            {"address": "2", "value": "9"},
        ])

    def test_last_cell_and_fresh_memory_each_run(self) -> None:
        """Граница 16383 разрешена, новый процесс начинает с нулевой памяти."""
        self.program.write_bytes(encode("load", 16383, 19))
        first = self.call_cli("16383", "16383")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(
            self.read_dump(), [{"address": "16383", "value": "19"}]
        )
        self.program.write_bytes(b"")
        second = self.call_cli("16383", "16383")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(self.read_dump(), [{"address": "16383", "value": "0"}])

    def test_read_and_write_in_binary_program(self) -> None:
        """Выполнение байткода различает чтение и запись через указатель."""
        self.program.write_bytes(b"".join([
            encode("load", 0, 12),
            encode("load", 1, 100),
            encode("load", 101, 7),
            encode("read", 1, 1, 4),
            encode("write", 0, 1, 2),
            encode("write", 4, 1, 0),
        ]))
        result = self.call_cli("100", "102")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read_dump(), [
            {"address": "100", "value": "7"},
            {"address": "101", "value": "7"},
            {"address": "102", "value": "12"},
        ])

    def test_copy_example_through_cli(self) -> None:
        """CSV-пример копирования проходит битовое кодирование и CLI."""
        example = ROOT / "examples" / "copy.csv"
        encoded = []
        with example.open(encoding="utf-8", newline="") as source:
            for row in csv.DictReader(source):
                values = (row[key] for key in ("B", "C", "D", "E"))
                operands = [int(value) for value in values if value != ""]
                encoded.append(encode(row["command"], *operands))
        self.program.write_bytes(b"".join(encoded))
        result = self.call_cli("200", "203")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            [int(row["value"]) for row in self.read_dump()],
            [17, 5, 999, 0],
        )

    def test_invalid_bytecode_preserves_existing_output(self) -> None:
        """Неполная команда, неверный opcode и резервные биты отвергаются."""
        self.output.parent.mkdir(parents=True)
        self.output.write_text("preserve", encoding="utf-8")
        corrupted = [
            b"\x03", bytes(INSTRUCTION_SIZE),
            encode("load", 1, 2)[:-1] + b"\x80",
        ]
        for bytecode in corrupted:
            with self.subTest(bytecode=bytecode):
                self.program.write_bytes(bytecode)
                self.assert_failed(self.call_cli())
                content = self.output.read_text(encoding="utf-8")
                self.assertEqual(content, "preserve")

    def test_out_of_bounds_indirect_address_creates_no_dump(self) -> None:
        """Выход вычисленного адреса за память завершает процесс с ошибкой."""
        self.program.write_bytes(
            encode("load", 1, 16383) + encode("read", 1, 1, 2)
        )
        result = self.call_cli()
        self.assert_failed(result)
        self.assertIn("Адрес памяти", result.stderr)
        self.assertFalse(self.output.exists())

    def test_invalid_ranges_and_non_decimal_arguments(self) -> None:
        """Ошибочные диапазоны и недесятичные записи не создают дамп."""
        self.program.write_bytes(b"")
        ranges = [
            ("-1", "0"), ("2", "1"), ("0", "16384"),
            ("16384", "16384"), ("0x0", "1"), ("0_0", "1"),
        ]
        for start, end in ranges:
            with self.subTest(start=start, end=end):
                self.assert_failed(self.call_cli(start, end))
                self.assertFalse(self.output.exists())

    def test_same_input_and_output_rejected(self) -> None:
        """Запрет перезаписи действует для совпадающего пути и ссылок."""
        original = encode("load", 1, 12)
        self.program.write_bytes(original)
        symlink = self.directory / "symlink.bin"
        hardlink = self.directory / "hardlink.bin"
        symlink.symlink_to(self.program)
        os.link(self.program, hardlink)
        for output in (self.program, symlink, hardlink):
            with self.subTest(output=output):
                self.output = output
                self.assert_failed(self.call_cli())
                self.assertEqual(self.program.read_bytes(), original)

    def test_missing_input_reports_error(self) -> None:
        """Несуществующий входной файл выдаёт сообщение, а не трассировку."""
        self.assert_failed(self.call_cli())
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
