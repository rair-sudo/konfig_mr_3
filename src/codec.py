"""Кодирование и строгое декодирование машинных команд УВМ."""

from .language import (
    FIELD_WIDTHS,
    INSTRUCTION_BYTES,
    OPCODE_BITS,
    OPCODES,
    Instruction,
    validate_instruction,
)


OPCODE_MASK = (1 << OPCODE_BITS) - 1
NAMES_BY_OPCODE = {opcode: name for name, opcode in OPCODES.items()}


def encode_instruction(instruction: Instruction) -> bytes:
    """Проверить и упаковать одну команду в 7 байт little endian."""
    validate_instruction(instruction)
    value = OPCODES[instruction.name]
    offset = OPCODE_BITS
    widths = FIELD_WIDTHS[instruction.name]
    for operand, width in zip(instruction.operands, widths):
        value |= operand << offset
        offset += width
    return value.to_bytes(INSTRUCTION_BYTES, byteorder="little")


def encode_program(instructions: list[Instruction]) -> bytes:
    """Закодировать список команд в непрерывную последовательность байтов."""
    return b"".join(encode_instruction(item) for item in instructions)


def decode_instruction(data: bytes, position: int) -> Instruction:
    """Декодировать одну команду и проверить неиспользуемые биты."""
    if not isinstance(data, bytes) or len(data) != INSTRUCTION_BYTES:
        raise ValueError("команда должна состоять из 7 байтов")
    value = int.from_bytes(data, byteorder="little")
    opcode = value & OPCODE_MASK
    if opcode not in NAMES_BY_OPCODE:
        raise ValueError(f"байт {position}: неизвестный код операции {opcode}")
    name = NAMES_BY_OPCODE[opcode]
    offset = OPCODE_BITS
    operands = []
    for width in FIELD_WIDTHS[name]:
        operands.append((value >> offset) & ((1 << width) - 1))
        offset += width
    if value >> offset:
        raise ValueError(f"байт {position}: ненулевые зарезервированные биты")
    instruction = Instruction(name, tuple(operands))
    validate_instruction(instruction)
    return instruction


def decode_program(data: bytes) -> list[Instruction]:
    """Декодировать поток с проверкой размера и формата каждой команды."""
    if not isinstance(data, bytes):
        raise ValueError("машинная программа должна быть объектом bytes")
    if len(data) % INSTRUCTION_BYTES:
        raise ValueError("размер машинной программы должен быть кратен 7")
    return [
        decode_instruction(data[offset:offset + INSTRUCTION_BYTES], offset)
        for offset in range(0, len(data), INSTRUCTION_BYTES)
    ]
