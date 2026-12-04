"""Тесты разбора команд и проверки формата CSV."""

import tempfile
import unittest
from pathlib import Path

from src.language import FIELD_NAMES, FIELD_WIDTHS, Instruction, parse_source


HEADER = "command,B,C,D,E\n"
EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "spec.csv"
SPEC_INSTRUCTIONS = [
    Instruction("load", (814, 142)),
    Instruction("read", (269, 860, 576)),
    Instruction("write", (509, 283, 237)),
    Instruction("max", (281, 103, 755, 40)),
]


class LanguageTest(unittest.TestCase):
    """Проверки разбора без зависимости от файлов за пределами примеров."""

    def parse_text(self, text: str) -> list[Instruction]:
        """Создать временный источник и вернуть разобранные команды."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.csv"
            path.write_text(text, encoding="utf-8", newline="")
            return parse_source(path)

    def test_specification_examples(self) -> None:
        """Все поля четырёх команд совпадают с заданием."""
        self.assertEqual(parse_source(EXAMPLE), SPEC_INSTRUCTIONS)

    def test_bom_blank_lines_crlf_and_leading_zeroes(self) -> None:
        """BOM, пустые строки, CRLF и десятичные нули поддерживаются."""
        text = "\ufeff\r\n  \r\ncommand,B,C,D,E\r\nload,0001,0002,,\r\n\r\n"
        self.assertEqual(self.parse_text(text), [Instruction("load", (1, 2))])

    def test_empty_program(self) -> None:
        """Программа из одного заголовка допустима."""
        self.assertEqual(self.parse_text(HEADER), [])

    def test_all_zeroes_and_maxima(self) -> None:
        """Для каждого поля допустимы обе границы его диапазона."""
        for name, widths in FIELD_WIDTHS.items():
            for values in ([0] * len(widths), [(1 << w) - 1 for w in widths]):
                with self.subTest(name=name, values=values):
                    cells = [str(value) for value in values]
                    cells += [""] * (len(FIELD_NAMES) - len(cells))
                    row = ",".join([name] + cells)
                    expected = [Instruction(name, tuple(values))]
                    self.assertEqual(self.parse_text(HEADER + row), expected)

    def test_each_field_rejects_overflow(self) -> None:
        """Переполнение любого поля диагностируется с именем и номером."""
        for name, widths in FIELD_WIDTHS.items():
            for index, width in enumerate(widths):
                with self.subTest(name=name, field=FIELD_NAMES[index]):
                    cells = ["0"] * len(widths)
                    cells[index] = str(1 << width)
                    cells += [""] * (len(FIELD_NAMES) - len(cells))
                    text = HEADER + ",".join([name] + cells)
                    message = f"строка 2: поле {FIELD_NAMES[index]}: максимум"
                    with self.assertRaisesRegex(ValueError, message):
                        self.parse_text(text)

    def test_invalid_integer_spellings(self) -> None:
        """Принимаются только непустые ASCII-десятичные цифры."""
        invalid = ("", "-1", "+1", "1.0", "0x1", "1e1", " 1", "1 ", "١")
        for value in invalid:
            with self.subTest(value=value):
                text = HEADER + f"load,{value},0,,\n"
                with self.assertRaisesRegex(ValueError, "строка 2: поле B"):
                    self.parse_text(text)

    def test_extremely_long_integer(self) -> None:
        """Огромное число не ломает проверку из-за лимита преобразования int."""
        zeroes = "0" * 5000
        valid = HEADER + f"load,{zeroes}1,0,,\n"
        self.assertEqual(self.parse_text(valid), [Instruction("load", (1, 0))])
        invalid = HEADER + f"load,{'9' * 5000},0,,\n"
        with self.assertRaisesRegex(ValueError, "строка 2: поле B: максимум"):
            self.parse_text(invalid)

    def test_unused_columns_must_be_empty(self) -> None:
        """Во всех командах неиспользуемые поля запрещено заполнять."""
        rows = (
            ("load,1,2,3,", "D"),
            ("load,1,2,,4", "E"),
            ("read,1,2,3,4", "E"),
            ("write,1,2,3,4", "E"),
        )
        for row, field in rows:
            with self.subTest(row=row):
                message = f"строка 2: поле {field}"
                with self.assertRaisesRegex(ValueError, message):
                    self.parse_text(HEADER + row)

    def test_unknown_or_uppercase_command(self) -> None:
        """Мнемоники должны совпадать точно и быть в нижнем регистре."""
        for name in ("LOAD", "foo", "", " load"):
            with self.subTest(name=name):
                text = HEADER + f"{name},1,2,,\n"
                message = "строка 2: неизвестная"
                with self.assertRaisesRegex(ValueError, message):
                    self.parse_text(text)

    def test_header_must_match_exactly(self) -> None:
        """Заголовок обязателен и содержит ровно указанные имена полей."""
        for header in ("", "B,C,D,E", "command,b,C,D,E", "command,B,C,D,E,"):
            with self.subTest(header=header):
                with self.assertRaisesRegex(ValueError, "строка 1:.*заголовок"):
                    self.parse_text(header + "\n")

    def test_column_count_and_line_number(self) -> None:
        """Число колонок строгое, пустые строки учитываются в номерах."""
        for row in ("load,1,2,", "load,1,2,,,", ",,,,", '""', '"   "'):
            with self.subTest(row=row):
                text = HEADER + "\n" + row + "\n"
                with self.assertRaisesRegex(ValueError, "строка 3:"):
                    self.parse_text(text)

    def test_multiline_record_reports_start_line(self) -> None:
        """Номер ошибки относится к началу многострочной CSV-записи."""
        text = HEADER + '\nload,"1\n2",3,,\n'
        with self.assertRaisesRegex(ValueError, "строка 3: поле B"):
            self.parse_text(text)

    def test_malformed_csv_reports_line(self) -> None:
        """Незакрытая кавычка приводит к понятной ошибке CSV."""
        with self.assertRaisesRegex(ValueError, "строка 2: ошибка CSV"):
            self.parse_text(HEADER + 'load,"1,2,,')


if __name__ == "__main__":
    unittest.main()
