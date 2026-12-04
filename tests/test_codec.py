"""Тесты двоичного кодека команд виртуальной машины."""

import random
import unittest

from src.codec import decode_instruction, decode_program, encode_program
from src.language import FIELD_WIDTHS, INSTRUCTION_BYTES, OPCODES, Instruction


SPEC_INSTRUCTIONS = [
    Instruction("load", (814, 142)),
    Instruction("read", (269, 860, 576)),
    Instruction("write", (509, 283, 237)),
    Instruction("max", (281, 103, 755, 40)),
]
SPEC_BYTES = [
    bytes.fromhex("EE 32 38 02 00 00 00"),
    bytes.fromhex("D3 10 D7 00 24 00 00"),
    bytes.fromhex("D6 1F 6C 04 ED 00 00"),
    bytes.fromhex("9C D1 19 30 2F A0 00"),
]
SPEC_OFFSETS = {
    "load": (4, 18),
    "read": (4, 14, 28),
    "write": (4, 18, 32),
    "max": (4, 14, 28, 42),
}


class CodecTest(unittest.TestCase):
    """Независимые эталонные данные, границы и повреждённые входы."""

    def test_each_specification_instruction(self) -> None:
        """Все четыре эталона проверяются в обоих направлениях."""
        for instruction, expected in zip(SPEC_INSTRUCTIONS, SPEC_BYTES):
            with self.subTest(name=instruction.name):
                self.assertEqual(encode_program([instruction]), expected)
                self.assertEqual(decode_program(expected), [instruction])

    def test_specification_program(self) -> None:
        """Порядок команд и байтов сохраняется в общем потоке."""
        binary = b"".join(SPEC_BYTES)
        self.assertEqual(encode_program(SPEC_INSTRUCTIONS), binary)
        self.assertEqual(decode_program(binary), SPEC_INSTRUCTIONS)
        self.assertEqual(len(binary), 28)

    def test_empty_program(self) -> None:
        """Пустой поток соответствует пустому списку команд."""
        self.assertEqual(encode_program([]), b"")
        self.assertEqual(decode_program(b""), [])

    def test_boundary_values(self) -> None:
        """Нули, максимумы и одиночные биты всех полей сохраняются."""
        for name, widths in FIELD_WIDTHS.items():
            cases = [[0] * len(widths), [(1 << w) - 1 for w in widths]]
            for index, width in enumerate(widths):
                values = [0] * len(widths)
                values[index] = 1 << (width - 1)
                cases.append(values)
            for values in cases:
                with self.subTest(name=name, values=values):
                    instruction = Instruction(name, tuple(values))
                    binary = encode_program([instruction])
                    self.assertEqual(len(binary), INSTRUCTION_BYTES)
                    self.assertEqual(decode_program(binary), [instruction])

    def test_each_field_uses_specified_shift(self) -> None:
        """Положение каждого поля сверяется с независимыми сдвигами задания."""
        for name, widths in FIELD_WIDTHS.items():
            for index, width in enumerate(widths):
                for value in (1, 1 << (width - 1), (1 << width) - 1):
                    with self.subTest(name=name, index=index, value=value):
                        values = [0] * len(widths)
                        values[index] = value
                        instruction = Instruction(name, tuple(values))
                        shifted = value << SPEC_OFFSETS[name][index]
                        word = OPCODES[name] | shifted
                        expected = word.to_bytes(INSTRUCTION_BYTES, "little")
                        encoded = encode_program([instruction])
                        decoded = decode_program(expected)
                        self.assertEqual(encoded, expected)
                        self.assertEqual(decoded, [instruction])

    def test_random_round_trips(self) -> None:
        """Случайные допустимые программы обратимы для всех форматов."""
        generator = random.Random(4103)
        instructions = []
        for name, widths in FIELD_WIDTHS.items():
            for unused in range(100):
                operands = tuple(generator.randrange(1 << w) for w in widths)
                instructions.append(Instruction(name, operands))
        decoded = decode_program(encode_program(instructions))
        self.assertEqual(decoded, instructions)

    def test_every_field_rejects_underflow_and_overflow(self) -> None:
        """На кодировании проверяются диапазоны каждого поля каждой команды."""
        for name, widths in FIELD_WIDTHS.items():
            for index, width in enumerate(widths):
                for invalid in (-1, 1 << width):
                    with self.subTest(name=name, index=index, invalid=invalid):
                        values = [0] * len(widths)
                        values[index] = invalid
                        instruction = Instruction(name, tuple(values))
                        with self.assertRaisesRegex(ValueError, "поле"):
                            encode_program([instruction])

    def test_invalid_instruction_shapes_and_values(self) -> None:
        """Неверные имена, типы, число и типы операндов недопустимы."""
        invalid = (
            Instruction("LOAD", (0, 0)),
            Instruction("unknown", (0,)),
            Instruction(123, (0,)),
            Instruction("load", [0, 0]),
            Instruction("load", (0,)),
            Instruction("read", (0, 0, 0, 0)),
            Instruction("load", (True, 0)),
            Instruction("load", (1.0, 0)),
            Instruction("load", ("1", 0)),
            "load",
        )
        for instruction in invalid:
            with self.subTest(instruction=instruction):
                with self.assertRaises(ValueError):
                    encode_program([instruction])

    def test_rejects_partial_instructions(self) -> None:
        """Размер данных обязан быть кратным семи байтам."""
        for size in list(range(1, 7)) + list(range(8, 14)):
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError, "кратен 7"):
                    decode_program(bytes(size))

    def test_rejects_non_bytes(self) -> None:
        """Декодер принимает только байтовый объект."""
        for data in (None, "", bytearray(7)):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    decode_program(data)

    def test_single_instruction_rejects_wrong_size(self) -> None:
        """Вспомогательный декодер не принимает неполные или лишние байты."""
        for data in (b"", bytes(6), bytes(8), bytearray(7)):
            with self.subTest(data=data):
                with self.assertRaisesRegex(ValueError, "7 байтов"):
                    decode_instruction(data, 0)

    def test_all_unknown_opcodes(self) -> None:
        """Каждое неизвестное четырёхбитное значение A отклоняется."""
        for opcode in set(range(16)) - set(OPCODES.values()):
            with self.subTest(opcode=opcode):
                data = bytes([opcode]) + bytes(INSTRUCTION_BYTES - 1)
                with self.assertRaisesRegex(ValueError, "неизвестный код"):
                    decode_program(data)

    def test_each_reserved_bit(self) -> None:
        """Каждый незанятый бит должен быть нулевым, независимо от других."""
        total_bits = INSTRUCTION_BYTES * 8
        for name, widths in FIELD_WIDTHS.items():
            used_bits = 4 + sum(widths)
            for bit in range(used_bits, total_bits):
                with self.subTest(name=name, bit=bit):
                    value = OPCODES[name] | (1 << bit)
                    data = value.to_bytes(INSTRUCTION_BYTES, "little")
                    message = "зарезервированные"
                    with self.assertRaisesRegex(ValueError, message):
                        decode_program(data)

    def test_corrupt_later_instruction_reports_byte_offset(self) -> None:
        """Номер байта ошибки отражает позицию испорченной команды."""
        binary = SPEC_BYTES[0] + bytes(INSTRUCTION_BYTES)
        with self.assertRaisesRegex(ValueError, "байт 7: неизвестный"):
            decode_program(binary)


if __name__ == "__main__":
    unittest.main()
