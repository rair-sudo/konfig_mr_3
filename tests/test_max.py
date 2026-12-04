"""Тесты операции max с прямым и косвенным операндами."""

import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.language import Instruction
from src.vm import MEMORY_SIZE, VirtualMachine, VmError

ROOT = Path(__file__).resolve().parents[1]
OPCODES = {"load": 14, "max": 12}
SHIFTS = {"load": (4, 18), "max": (4, 14, 28, 42)}
INSTRUCTION_SIZE = 7


def encode_example() -> bytes:
    """Закодировать CSV-пример по разметке полей спецификации."""
    instructions = []
    example = ROOT / "examples" / "max_demo.csv"
    with example.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            name = row["command"]
            values = (row[key] for key in ("B", "C", "D", "E"))
            operands = [int(value) for value in values if value != ""]
            word = OPCODES[name]
            for value, shift in zip(operands, SHIFTS[name], strict=True):
                word |= value << shift
            instructions.append(word.to_bytes(INSTRUCTION_SIZE, "little"))
    return b"".join(instructions)


class MaxTests(unittest.TestCase):
    """Проверки результата, крайних адресов и совпадающих ячеек."""

    def setUp(self) -> None:
        """Создать новую машину для каждого теста."""
        self.machine = VirtualMachine()

    def test_first_second_and_equal_values(self) -> None:
        """Проверить выбор каждого операнда и равенство аргументов."""
        program = [
            Instruction("load", (10, 100)),
            Instruction("load", (20, 50)),
            Instruction("load", (100, 13)),
            Instruction("load", (101, 99)),
            Instruction("load", (102, 50)),
            Instruction("max", (0, 20, 10, 30)),
            Instruction("max", (1, 20, 10, 31)),
            Instruction("max", (2, 20, 10, 32)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[30:33], [50, 99, 50])

    def test_destination_aliases_first_operand(self) -> None:
        """Результат может перезаписать первый операнд."""
        program = [
            Instruction("load", (10, 100)),
            Instruction("load", (20, 50)),
            Instruction("load", (100, 99)),
            Instruction("max", (0, 20, 10, 20)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[20], 99)
        self.assertEqual(self.machine.memory[100], 99)

    def test_destination_aliases_second_operand(self) -> None:
        """Результат может перезаписать второй операнд."""
        program = [
            Instruction("load", (10, 100)),
            Instruction("load", (20, 75)),
            Instruction("load", (100, 20)),
            Instruction("max", (0, 20, 10, 100)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[100], 75)
        self.assertEqual(self.machine.memory[20], 75)

    def test_destination_aliases_pointer(self) -> None:
        """Результат не затирает указатель до вычисления второго адреса."""
        program = [
            Instruction("load", (10, 100)),
            Instruction("load", (20, 50)),
            Instruction("load", (101, 99)),
            Instruction("max", (1, 20, 10, 10)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[10], 99)
        self.assertEqual(self.machine.memory[101], 99)

    def test_all_fields_can_reference_same_cell(self) -> None:
        """Совпадение первого операнда, указателя, второго и результата."""
        program = [
            Instruction("load", (0, 0)),
            Instruction("max", (0, 0, 0, 0)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[0], 0)

    def test_boundary_addresses(self) -> None:
        """В операции max допустимы адреса 0 и 16383."""
        last = MEMORY_SIZE - 1
        program = [
            Instruction("load", (0, last)),
            Instruction("load", (last, 99)),
            Instruction("max", (0, last, 0, 0)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[0], 99)
        self.assertEqual(self.machine.memory[last], 99)

    def test_computed_out_of_bounds_preserves_destination(self) -> None:
        """Адрес 16384 отклоняется до записи результата."""
        self.machine.execute([
            Instruction("load", (10, MEMORY_SIZE - 1)),
            Instruction("load", (20, 77)),
        ])
        with self.assertRaisesRegex(VmError, "Адрес памяти"):
            self.machine.execute([Instruction("max", (1, 20, 10, 20))])
        self.assertEqual(self.machine.memory[20], 77)
        self.assertEqual(self.machine.memory[10], MEMORY_SIZE - 1)

    def test_invalid_direct_fields_and_arity(self) -> None:
        """Недопустимые смещения, адреса и число полей отклоняются."""
        invalid = [
            Instruction("max", (1 << 10, 0, 0, 0)),
            Instruction("max", (0, -1, 0, 0)),
            Instruction("max", (0, 0, MEMORY_SIZE, 0)),
            Instruction("max", (0, 0, 0, MEMORY_SIZE)),
            Instruction("max", (0, 0, 0)),
        ]
        for instruction in invalid:
            with self.subTest(instruction=instruction):
                with self.assertRaises(VmError):
                    self.machine.execute([instruction])

    def test_demo_example(self) -> None:
        """Пример демонстрирует max с двумя значениями и alias указателя."""
        example = Path(__file__).resolve().parents[1] / "examples"
        example = example / "max_demo.csv"
        with example.open(encoding="utf-8", newline="") as source:
            reader = csv.DictReader(source)
            self.assertEqual(reader.fieldnames, ["command", "B", "C", "D", "E"])
            program = []
            for row in reader:
                self.assertNotIn(None, row)
                values = (row[key] for key in ("B", "C", "D", "E"))
                operands = tuple(int(value) for value in values if value != "")
                program.append(Instruction(row["command"], operands))
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[200:202], [65, 92])
        self.assertEqual(self.machine.memory[10], 92)

    def test_demo_through_binary_cli(self) -> None:
        """Пример проходит декодирование, исполнение и выгрузку результатов."""
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["PYTHONIOENCODING"] = "utf-8"
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            program = directory / "max.bin"
            dump = directory / "max.csv"
            program.write_bytes(encode_example())
            command = [
                sys.executable, "-X", "utf8", "-m", "src.interpreter",
                str(program), str(dump), "200", "201",
            ]
            result = subprocess.run(
                command, cwd=ROOT, capture_output=True, text=True,
                encoding="utf-8", env=environment, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with dump.open(encoding="utf-8", newline="") as source:
                self.assertEqual(list(csv.DictReader(source)), [
                    {"address": "200", "value": "65"},
                    {"address": "201", "value": "92"},
                ])


if __name__ == "__main__":
    unittest.main()
