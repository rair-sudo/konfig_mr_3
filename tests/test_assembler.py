"""Интеграционные тесты интерфейса ассемблера второй стадии."""

import errno
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SPEC_SOURCE = PROJECT / "examples" / "spec.csv"
LINK_ERRNOS = {
    getattr(errno, name)
    for name in ("EACCES", "EPERM", "ENOSYS", "ENOTSUP", "EOPNOTSUPP")
    if hasattr(errno, name)
}
LINK_WINERRORS = {1, 50, 1314}
SPEC_BYTES = bytes.fromhex(
    "EE 32 38 02 00 00 00 "
    "D3 10 D7 00 24 00 00 "
    "D6 1F 6C 04 ED 00 00 "
    "9C D1 19 30 2F A0 00"
)
SPEC_LINES = [
    "0xEE, 0x32, 0x38, 0x02, 0x00, 0x00, 0x00",
    "0xD3, 0x10, 0xD7, 0x00, 0x24, 0x00, 0x00",
    "0xD6, 0x1F, 0x6C, 0x04, 0xED, 0x00, 0x00",
    "0x9C, 0xD1, 0x19, 0x30, 0x2F, 0xA0, 0x00",
]


class AssemblerTest(unittest.TestCase):
    """Проверить запуск модуля, файлы, сообщения и коды завершения."""

    def run_cli(self, source: Path, output: Path, *options: str):
        """Запустить настоящий CLI в отдельном процессе Python."""
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "src.assembler",
             str(source), str(output), *options],
            cwd=PROJECT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=environment,
            check=False,
        )

    def create_link(self, link: Path, source: Path, symbolic: bool) -> None:
        """Создать ссылку или пропустить только неподдерживаемый сценарий."""
        try:
            if symbolic:
                link.symlink_to(source)
            else:
                os.link(source, link)
        except NotImplementedError as error:
            self.skipTest(f"Создание ссылки недоступно: {error}")
        except OSError as error:
            if (error.errno in LINK_ERRNOS
                    or getattr(error, "winerror", None) in LINK_WINERRORS):
                self.skipTest(f"Создание ссылки недоступно: {error}")
            raise

    def assert_source_preserved(
        self, source: Path, output: Path, original: bytes
    ) -> None:
        """Проверить отказ от перезаписи и сохранность исходного файла."""
        result = self.run_cli(source, output)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("совпадают", result.stderr)
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(output.read_bytes(), original)

    @patch.dict(os.environ, {"PYTHONIOENCODING": "cp1251"})
    def test_specification_and_test_mode(self) -> None:
        """Четыре команды сохраняются точно и печатаются построчно."""
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "deep" / "out.bin"
            result = self.run_cli(SPEC_SOURCE, output, "--test")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(output.read_bytes(), SPEC_BYTES)
            self.assertEqual(result.stdout.splitlines(), [
                "Размер двоичного файла: 28 байт", *SPEC_LINES,
            ])

    def test_normal_mode_and_overwrite_existing_output(self) -> None:
        """Без --test записываются только байты, выводится только размер."""
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out.bin"
            output.write_bytes(b"old")
            result = self.run_cli(SPEC_SOURCE, output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "Размер двоичного файла: 28 байт\n")
            self.assertEqual(output.read_bytes(), SPEC_BYTES)

    def test_empty_program(self) -> None:
        """Пустая программа даёт пустой файл и размер ноль."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "empty.csv"
            output = Path(directory) / "empty.bin"
            source.write_text("command,B,C,D,E\n", encoding="utf-8")
            result = self.run_cli(source, output, "--test")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "Размер двоичного файла: 0 байт\n")
            self.assertEqual(output.read_bytes(), b"")

    def test_invalid_source_does_not_create_or_truncate_output(self) -> None:
        """Ошибка CSV выводится в stderr, прежний результат не повреждается."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "bad.csv"
            output = Path(directory) / "out.bin"
            text = "command,B,C,D,E\nload,-1,2,,\n"
            source.write_text(text, encoding="utf-8")
            output.write_bytes(b"old")
            result = self.run_cli(source, output, "--test")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("строка 2: поле B", result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertEqual(output.read_bytes(), b"old")

    def test_missing_source(self) -> None:
        """Отсутствующий исходный файл не создаёт выходной файл."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "missing.csv"
            output = Path(directory) / "subdir" / "out.bin"
            result = self.run_cli(source, output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Ошибка:", result.stderr)
            self.assertFalse(output.exists())
            self.assertFalse(output.parent.exists())

    def test_same_file_and_relative_spelling(self) -> None:
        """Запрет перезаписи действует также для эквивалентных путей."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.csv"
            original = SPEC_SOURCE.read_bytes()
            source.write_bytes(original)
            nested = source.parent / "nested"
            nested.mkdir()
            for output in (source, nested / ".." / source.name):
                with self.subTest(output=output):
                    self.assert_source_preserved(source, output, original)

    def test_symlink_to_source(self) -> None:
        """Символическая ссылка не обходит защиту входа."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.csv"
            original = SPEC_SOURCE.read_bytes()
            source.write_bytes(original)
            output = Path(directory) / "soft"
            self.create_link(output, source, symbolic=True)
            self.assert_source_preserved(source, output, original)

    def test_hardlink_to_source(self) -> None:
        """Жёсткая ссылка не обходит защиту входа."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.csv"
            original = SPEC_SOURCE.read_bytes()
            source.write_bytes(original)
            output = Path(directory) / "hard"
            self.create_link(output, source, symbolic=False)
            self.assert_source_preserved(source, output, original)

    def test_output_is_directory(self) -> None:
        """Ошибка записи в каталог обрабатывается без traceback."""
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_cli(SPEC_SOURCE, Path(directory))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Ошибка:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_symlink_loop(self) -> None:
        """Цикл ссылок сообщает об ошибке без аварийного traceback."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "loop.csv"
            output = Path(directory) / "out.bin"
            self.create_link(source, source, symbolic=True)
            result = self.run_cli(source, output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Ошибка:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(output.exists())

    def test_invalid_utf8(self) -> None:
        """Невалидная кодировка сообщает об ошибке без traceback."""
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid.csv"
            output = Path(directory) / "out.bin"
            source.write_bytes(b"\xff")
            result = self.run_cli(source, output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Ошибка:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
