"""Проверки базовых операций и модели памяти УВМ."""

import csv
import unittest
from pathlib import Path

from src.language import Instruction
from src.vm import MEMORY_SIZE, VirtualMachine, VmError


class VirtualMachineTests(unittest.TestCase):
    """Тесты исполнения инструкций и независимости состояний машин."""

    def setUp(self) -> None:
        """Создать новую машину для каждого теста."""
        self.machine = VirtualMachine()

    def test_zero_memory_and_independent_instances(self) -> None:
        """Каждая машина получает отдельную обнулённую память."""
        other = VirtualMachine()
        self.assertEqual(len(self.machine.memory), MEMORY_SIZE)
        self.assertEqual(self.machine.memory, [0] * MEMORY_SIZE)
        self.machine.execute([Instruction("load", (0, 15))])
        self.assertEqual(other.memory[0], 0)
        self.assertIsNot(self.machine.memory, other.memory)

    def test_memory_persists_between_execute_calls(self) -> None:
        """Повторный вызов execute не очищает уже записанные данные."""
        self.machine.execute([Instruction("load", (23, 345))])
        self.machine.execute([Instruction("load", (24, 678))])
        self.assertEqual(self.machine.memory[23:25], [345, 678])

    def test_program_is_separate_from_data(self) -> None:
        """Изменение памяти не изменяет список и поля инструкций."""
        program = [Instruction("load", (0, 19)), Instruction("load", (1, 4))]
        self.machine.execute(program)
        self.machine.memory[0] = 88
        self.assertEqual(program[0], Instruction("load", (0, 19)))
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[0:2], [19, 4])

    def test_read_and_write_have_different_field_roles(self) -> None:
        """read читает по C+B в D, write пишет из B по C+D."""
        program = [
            Instruction("load", (5, 100)),
            Instruction("load", (7, 456)),
            Instruction("load", (101, 47)),
            Instruction("load", (102, 79)),
            Instruction("read", (1, 5, 60)),
            Instruction("write", (7, 5, 2)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[60], 47)
        self.assertEqual(self.machine.memory[101], 47)
        self.assertEqual(self.machine.memory[102], 456)
        self.assertEqual(self.machine.memory[7], 456)

    def test_read_destination_can_be_pointer(self) -> None:
        """Чтение вычисляет адрес до перезаписи ячейки указателя."""
        program = [
            Instruction("load", (20, 100)),
            Instruction("load", (102, 42)),
            Instruction("read", (2, 20, 20)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[20], 42)
        self.assertEqual(self.machine.memory[102], 42)

    def test_write_pointer_may_be_destination(self) -> None:
        """При совпадении адреса указателя с результатом он читается первым."""
        program = [
            Instruction("load", (30, 30)),
            Instruction("load", (31, 7)),
            Instruction("write", (31, 30, 0)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[30], 7)

    def test_write_source_may_be_pointer(self) -> None:
        """Значение общего источника и указателя не меняется до записи."""
        program = [
            Instruction("load", (30, 100)),
            Instruction("write", (30, 30, 0)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[30], 100)
        self.assertEqual(self.machine.memory[100], 100)

    def test_direct_and_indirect_boundary_addresses(self) -> None:
        """Ячейки 0 и 16383 допустимы для чтения и записи."""
        last = MEMORY_SIZE - 1
        program = [
            Instruction("load", (0, last)),
            Instruction("load", (last, 73)),
            Instruction("read", (0, 0, 1)),
            Instruction("load", (2, 0)),
            Instruction("write", (1, 2, 0)),
        ]
        self.machine.execute(program)
        self.assertEqual(self.machine.memory[1], 73)
        self.assertEqual(self.machine.memory[0], 73)
        self.assertEqual(self.machine.memory[last], 73)

    def test_indirect_overflow_does_not_write(self) -> None:
        """Вычисленный адрес 16384 запрещён для read и write."""
        self.machine.execute([
            Instruction("load", (5, MEMORY_SIZE - 1)),
            Instruction("load", (6, 123)),
        ])
        for instruction in (
            Instruction("read", (1, 5, 6)),
            Instruction("write", (6, 5, 1)),
        ):
            with self.subTest(instruction=instruction):
                with self.assertRaisesRegex(VmError, "Адрес памяти"):
                    self.machine.execute([instruction])
                self.assertEqual(self.machine.memory[6], 123)

    def test_invalid_direct_address_and_fields(self) -> None:
        """Проверяются прямые адреса, отрицательные значения и ширина полей."""
        invalid = [
            Instruction("load", (-1, 1)),
            Instruction("load", (MEMORY_SIZE, 1)),
            Instruction("load", (1, -1)),
            Instruction("load", (1, 1 << 26)),
            Instruction("read", (-1, 0, 0)),
            Instruction("read", (1 << 10, 0, 0)),
            Instruction("write", (0, MEMORY_SIZE, 0)),
        ]
        for instruction in invalid:
            with self.subTest(instruction=instruction):
                with self.assertRaises(VmError):
                    self.machine.execute([instruction])

    def test_unknown_command_and_wrong_arity(self) -> None:
        """Ошибки интерфейса инструкции описываются без аварии адресации."""
        invalid = [Instruction("other", ()), Instruction("load", (1,))]
        for instruction in invalid:
            with self.subTest(instruction=instruction):
                with self.assertRaises(VmError):
                    self.machine.execute([instruction])

    def test_copy_example(self) -> None:
        """Пример копирует четыре числа, не меняя исходный массив."""
        example = Path(__file__).resolve().parents[1] / "examples" / "copy.csv"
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
        expected = [17, 5, 999, 0]
        self.assertEqual(self.machine.memory[100:104], expected)
        self.assertEqual(self.machine.memory[200:204], expected)


if __name__ == "__main__":
    unittest.main()
