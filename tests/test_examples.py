"""Сквозные проверки программ поэлементного максимума."""

import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.codec import decode_program, encode_program
from src.language import parse_source
from src.vm import VirtualMachine


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
MEMORY_SIZE = 16384
VECTOR_START = 100
VECTOR_LENGTH = 7
VECTOR_STOP = VECTOR_START + VECTOR_LENGTH
SCALAR_ADDRESS = 5
BASE_ADDRESS = 6
SCALAR = 208
INSTRUCTION_SIZE = 7
LOAD_OPCODE = 14
MAX_OPCODE = 12
B_SHIFT = 4
LOAD_C_SHIFT = 18
MAX_C_SHIFT = 14
MAX_D_SHIFT = 28
MAX_E_SHIFT = 42
INITIAL_INSTRUCTIONS = VECTOR_LENGTH + 2
PROGRAM_INSTRUCTIONS = INITIAL_INSTRUCTIONS + VECTOR_LENGTH

CASES = {
    "vector1.csv": (
        (0, 1, 207, 208, 209, 350, 1024),
        (208, 208, 208, 208, 209, 350, 1024),
    ),
    "vector2.csv": (
        (208, 207, 209, 67108863, 42, 4096, 200),
        (208, 208, 209, 67108863, 208, 4096, 208),
    ),
    "vector3.csv": (
        (1000, 208, 5, 209, 150, 67108862, 207),
        (1000, 208, 208, 209, 208, 67108862, 208),
    ),
}


def expected_binary(values):
    """Собрать эталонные семь байтов каждой ожидаемой инструкции."""
    loads = list(enumerate(values, VECTOR_START))
    loads.extend(((SCALAR_ADDRESS, SCALAR), (BASE_ADDRESS, VECTOR_START)))
    words = [
        LOAD_OPCODE | (address << B_SHIFT) | (value << LOAD_C_SHIFT)
        for address, value in loads
    ]
    for offset in range(VECTOR_LENGTH):
        word = MAX_OPCODE | (offset << B_SHIFT)
        word |= SCALAR_ADDRESS << MAX_C_SHIFT
        word |= BASE_ADDRESS << MAX_D_SHIFT
        word |= (VECTOR_START + offset) << MAX_E_SHIFT
        words.append(word)
    return b"".join(word.to_bytes(INSTRUCTION_SIZE, "little") for word in words)


class ExampleTests(unittest.TestCase):
    """Проверка трёх самостоятельных программ от CSV до памяти."""

    def assert_memory(self, program, vector):
        """Проверить весь образ памяти, а не только заданный диапазон."""
        machine = VirtualMachine()
        machine.execute(program)
        expected = [0] * MEMORY_SIZE
        expected[SCALAR_ADDRESS] = SCALAR
        expected[BASE_ADDRESS] = VECTOR_START
        expected[VECTOR_START:VECTOR_STOP] = vector
        self.assertIsInstance(machine.memory, list)
        self.assertEqual(machine.memory, expected)

    def test_parse_encode_decode_execute(self):
        """Сопоставить поля инструкций, байты и полную память с эталоном."""
        for name, (initial, result) in CASES.items():
            with self.subTest(example=name):
                self.assertEqual(len(set(initial)), VECTOR_LENGTH)
                program = parse_source(EXAMPLES / name)
                self.assertEqual(len(program), PROGRAM_INSTRUCTIONS)
                encoded = encode_program(program)
                expected_size = PROGRAM_INSTRUCTIONS * INSTRUCTION_SIZE
                self.assertEqual(len(encoded), expected_size)
                self.assertEqual(encoded, expected_binary(initial))
                decoded = decode_program(encoded)
                self.assertEqual(decoded, program)
                self.assertEqual(encode_program(decoded), encoded)
                self.assert_memory(program[:INITIAL_INSTRUCTIONS], initial)
                self.assert_memory(decoded, result)

    def run_cli(self, *arguments):
        """Выполнить модуль как приложение и проверить код завершения."""
        environment = os.environ.copy()
        environment["PYTHONIOENCODING"] = "utf-8"
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        command = [sys.executable, "-X", "utf8", "-m", *arguments]
        result = subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True,
            encoding="utf-8", env=environment,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    @patch.dict(os.environ, {"PYTHONIOENCODING": "cp1251"})
    def test_cli_memory_dumps(self):
        """Проверить CSV-дамп каждого примера через оба CLI."""
        for name, (_, values) in CASES.items():
            with self.subTest(example=name):
                with tempfile.TemporaryDirectory(dir=ROOT) as directory:
                    binary = Path(directory) / "program.bin"
                    dump = Path(directory) / "dump.csv"
                    result = self.run_cli(
                        "src.assembler", str(EXAMPLES / name),
                        str(binary), "--test",
                    )
                    self.assertIn("0x", result.stdout)
                    expected = expected_binary(CASES[name][0])
                    self.assertEqual(binary.read_bytes(), expected)
                    self.run_cli(
                        "src.interpreter", str(binary), str(dump),
                        str(VECTOR_START), str(VECTOR_STOP - 1),
                    )
                    with dump.open(encoding="utf-8", newline="") as stream:
                        rows = list(csv.reader(stream))
                    expected = [["address", "value"]]
                    expected.extend(
                        [str(address), str(value)]
                        for address, value in enumerate(values, VECTOR_START)
                    )
                    self.assertEqual(rows, expected)


if __name__ == "__main__":
    unittest.main()
