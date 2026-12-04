"""Исполнение команд УВМ с отдельной памятью данных и операцией max."""

from src.language import Instruction

MEMORY_SIZE = 1 << 14
OFFSET_LIMIT = 1 << 10
CONSTANT_LIMIT = 1 << 26
MIN_VALUE = 0


class VmError(ValueError):
    """Ошибка исполнения инструкции или адресации памяти."""


class VirtualMachine:
    """Машина с постоянной между вызовами execute памятью данных."""

    def __init__(self) -> None:
        """Создать независимую память, заполненную нулями."""
        self.memory: list[int] = [0] * MEMORY_SIZE

    def execute(self, program: list[Instruction]) -> None:
        """Последовательно исполнить инструкции в текущей памяти."""
        for instruction in program:
            self._execute_instruction(instruction)

    def _execute_instruction(self, instruction: Instruction) -> None:
        """Выбрать обработчик и проверить число полей инструкции."""
        handlers = {
            "load": (self._load, 2),
            "read": (self._read, 3),
            "write": (self._write, 3),
            "max": (self._max, 4),
        }
        if instruction.name not in handlers:
            raise VmError(f"Неизвестная команда: {instruction.name}")
        handler, operand_count = handlers[instruction.name]
        if len(instruction.operands) != operand_count:
            raise VmError(f"Неверное число полей команды {instruction.name}")
        handler(instruction.operands)

    @staticmethod
    def _check_field(value: int, limit: int, label: str) -> None:
        """Проверить тип и допустимый диапазон поля."""
        if type(value) is not int or not MIN_VALUE <= value < limit:
            raise VmError(f"{label} вне допустимого диапазона: {value}")

    def _address(self, value: int) -> int:
        """Проверить прямой или вычисленный адрес памяти данных."""
        self._check_field(value, MEMORY_SIZE, "Адрес памяти")
        return value

    def _load(self, operands: tuple[int, ...]) -> None:
        """Записать константу C по прямому адресу B."""
        destination, value = operands
        self._address(destination)
        self._check_field(value, CONSTANT_LIMIT, "Константа C")
        self.memory[destination] = value

    def _read(self, operands: tuple[int, ...]) -> None:
        """Прочитать по косвенному адресу и записать в ячейку D."""
        offset, pointer, destination = operands
        self._check_field(offset, OFFSET_LIMIT, "Смещение B")
        self._address(pointer)
        self._address(destination)
        source = self._address(self.memory[pointer] + offset)
        self.memory[destination] = self.memory[source]

    def _write(self, operands: tuple[int, ...]) -> None:
        """Записать значение ячейки B по косвенному адресу."""
        source, pointer, offset = operands
        self._address(source)
        self._address(pointer)
        self._check_field(offset, OFFSET_LIMIT, "Смещение D")
        destination = self._address(self.memory[pointer] + offset)
        self.memory[destination] = self.memory[source]

    def _max(self, operands: tuple[int, ...]) -> None:
        """Сохранить максимум прямого и косвенного операндов в E."""
        offset, first_address, pointer, destination = operands
        self._check_field(offset, OFFSET_LIMIT, "Смещение B")
        self._address(first_address)
        self._address(pointer)
        self._address(destination)
        second_address = self._address(self.memory[pointer] + offset)
        first = self.memory[first_address]
        second = self.memory[second_address]
        self.memory[destination] = max(first, second)
