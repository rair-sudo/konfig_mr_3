"""Проверки демонстрационного запуска в изолированных каталогах."""

import contextlib
import errno
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from src import demo


ROOT = Path(__file__).resolve().parents[1]
SOURCE = "command,B,C,D,E\nload,100,17,,\nload,106,42,,\n"
BINARY = bytes.fromhex("4e 06 44 00 00 00 00 ae 06 a8 00 00 00 00")
DUMP = (
    "address,value\n100,17\n101,0\n102,0\n103,0\n"
    "104,0\n105,0\n106,42\n"
)
LINK_ERRORS = {errno.EACCES, errno.EPERM, errno.ENOSYS, errno.ENOTSUP}
LINK_WINERRORS = {1, 50, 1314}


class DemoTests(unittest.TestCase):
    """Файлы каждого теста находятся вне каталога проекта."""

    def setUp(self) -> None:
        """Создать самостоятельный CSV и существующие выходные файлы."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.source = self.directory / "examples" / "vector1.csv"
        self.binary = self.directory / "output" / "program.bin"
        self.dump = self.directory / "output" / "dump.csv"
        self.source.parent.mkdir()
        self.binary.parent.mkdir()
        self.source.write_text(SOURCE, encoding="utf-8")
        self.binary.write_bytes(b"old binary")
        self.dump.write_bytes(b"old dump")

    def assert_rejected(self, source: Path, binary: Path, dump: Path) -> None:
        """Проверить отказ до изменения любого из заданных файлов."""
        paths = (source, binary, dump)
        before = [path.read_bytes() for path in paths]
        with self.assertRaisesRegex(ValueError, "совпадают"):
            with contextlib.redirect_stdout(io.StringIO()):
                demo.run_demo(source, binary, dump)
        self.assertEqual([path.read_bytes() for path in paths], before)

    def make_link(self, target: Path, link: Path, symbolic: bool) -> None:
        """Пропустить только тест ссылки при отсутствии прав или поддержки."""
        try:
            if symbolic:
                link.symlink_to(target)
            else:
                os.link(target, link)
        except NotImplementedError as error:
            self.skipTest(f"Ссылки не поддерживаются: {error}")
        except OSError as error:
            if (error.errno in LINK_ERRORS
                    or getattr(error, "winerror", None) in LINK_WINERRORS):
                self.skipTest(f"Нельзя создать ссылку: {error}")
            raise

    def check_linked_pairs(self, symbolic: bool) -> None:
        """Проверить каждую пару путей с заданным типом ссылки."""
        cases = (
            ("source_binary", self.source, "binary"),
            ("source_dump", self.source, "dump"),
            ("binary_dump", self.binary, "dump"),
        )
        for name, target, position in cases:
            with self.subTest(pair=name):
                link = self.directory / name
                self.make_link(target, link, symbolic)
                binary = link if position == "binary" else self.binary
                dump = link if position == "dump" else self.dump
                self.assert_rejected(self.source, binary, dump)

    def call_module(self) -> subprocess.CompletedProcess:
        """Запустить модуль с временной текущей папкой и импортом проекта."""
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["PYTHONIOENCODING"] = "utf-8"
        environment["PYTHONPATH"] = os.pathsep.join(
            (str(ROOT), environment.get("PYTHONPATH", ""))
        )
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "src.demo"],
            cwd=self.directory, env=environment, capture_output=True,
            text=True, encoding="utf-8", timeout=20, check=False,
        )

    def test_source_is_binary(self) -> None:
        """Исходный файл нельзя использовать как бинарный результат."""
        self.assert_rejected(self.source, self.source, self.dump)

    def test_source_is_dump(self) -> None:
        """Исходный файл нельзя использовать как дамп после ассемблирования."""
        self.assert_rejected(self.source, self.binary, self.source)

    def test_binary_is_dump(self) -> None:
        """Бинарный результат нельзя использовать также как дамп."""
        self.assert_rejected(self.source, self.binary, self.binary)

    def test_equivalent_paths(self) -> None:
        """Нормализация пути обнаруживает совпадение до записи."""
        nested = self.directory / "nested"
        nested.mkdir()
        equivalent = nested / ".." / "examples" / "vector1.csv"
        self.assert_rejected(self.source, self.binary, equivalent)

    def test_missing_equivalent_outputs(self) -> None:
        """Одинаковые ещё не созданные файлы запрещены до создания папок."""
        target = self.directory / "missing" / "result"
        equivalent = target.parent / "." / target.name
        with self.assertRaisesRegex(ValueError, "совпадают"):
            demo.run_demo(self.source, target, equivalent)
        self.assertFalse(target.parent.exists())
        self.assertEqual(self.source.read_text(encoding="utf-8"), SOURCE)

    def test_hardlinks(self) -> None:
        """Жёсткие ссылки во всех трёх парах отклоняются без изменений."""
        self.check_linked_pairs(symbolic=False)

    def test_symlinks(self) -> None:
        """Символьные ссылки во всех трёх парах отклоняются без изменений."""
        self.check_linked_pairs(symbolic=True)

    def test_symlink_to_missing_binary(self) -> None:
        """Дамп не может указывать на ещё не созданный бинарный файл."""
        self.binary.unlink()
        self.dump.unlink()
        self.make_link(self.binary, self.dump, symbolic=True)
        with self.assertRaisesRegex(ValueError, "совпадают"):
            demo.run_demo(self.source, self.binary, self.dump)
        self.assertFalse(self.binary.exists())
        self.assertTrue(self.dump.is_symlink())
        self.assertEqual(self.source.read_text(encoding="utf-8"), SOURCE)

    def test_run_demo_success(self) -> None:
        """Программа и дамп записываются, а исходник остаётся неизменным."""
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            demo.run_demo(self.source, self.binary, self.dump)
        self.assertEqual(self.source.read_text(encoding="utf-8"), SOURCE)
        self.assertEqual(self.binary.read_bytes(), BINARY)
        self.assertEqual(self.dump.read_text(encoding="utf-8"), DUMP)
        self.assertIn("0x4E, 0x06, 0x44", output.getvalue())
        self.assertTrue(output.getvalue().endswith(DUMP))

    def test_default_module_in_temporary_directory(self) -> None:
        """Модуль использует текущую папку и сам создаёт каталог выхода."""
        self.binary.unlink()
        self.dump.unlink()
        self.binary.parent.rmdir()
        result = self.call_module()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(self.binary.read_bytes(), BINARY)
        self.assertEqual(self.dump.read_text(encoding="utf-8"), DUMP)
        self.assertTrue(result.stdout.endswith(DUMP))
        self.assertEqual(self.source.read_text(encoding="utf-8"), SOURCE)

    def test_invalid_source_preserves_outputs(self) -> None:
        """Ошибка чтения исходного CSV не изменяет прежние результаты."""
        self.source.write_text("invalid header\n", encoding="utf-8")
        before_binary = self.binary.read_bytes()
        before_dump = self.dump.read_bytes()
        result = self.call_module()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Ошибка:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.binary.read_bytes(), before_binary)
        self.assertEqual(self.dump.read_bytes(), before_dump)
        self.assertEqual(
            self.source.read_text(encoding="utf-8"), "invalid header\n"
        )

    def test_missing_source_preserves_outputs(self) -> None:
        """Ошибка открытия отсутствующего CSV не меняет выходные файлы."""
        self.source.unlink()
        result = self.call_module()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Ошибка:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.binary.read_bytes(), b"old binary")
        self.assertEqual(self.dump.read_bytes(), b"old dump")

    def test_module_rejects_linked_dump(self) -> None:
        """CLI не портит исходный CSV и бинарник при ссылке дампа на CSV."""
        self.dump.unlink()
        self.make_link(self.source, self.dump, symbolic=True)
        before_binary = self.binary.read_bytes()
        result = self.call_module()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Ошибка:", result.stderr)
        self.assertIn("совпадают", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.source.read_text(encoding="utf-8"), SOURCE)
        self.assertEqual(self.binary.read_bytes(), before_binary)
        self.assertTrue(self.dump.is_symlink())

    def test_module_rejects_symlink_loop(self) -> None:
        """Цикл ссылок вызывает ошибку без изменения выходных файлов."""
        self.dump.unlink()
        self.make_link(self.dump, self.dump, symbolic=True)
        result = self.call_module()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Ошибка:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.binary.read_bytes(), b"old binary")
        self.assertTrue(self.dump.is_symlink())
        self.assertEqual(self.source.read_text(encoding="utf-8"), SOURCE)

    def test_main_reports_expected_errors(self) -> None:
        """Ошибки всех запрошенных типов попадают в stderr без трассировки."""
        for error in (OSError("io"), ValueError("value"), RuntimeError("run")):
            with self.subTest(error=error):
                output = io.StringIO()
                with mock.patch.object(demo, "run_demo", side_effect=error):
                    with contextlib.redirect_stderr(output):
                        result = demo.main()
                self.assertNotEqual(result, 0)
                self.assertIn(f"Ошибка: {error}", output.getvalue())
                self.assertNotIn("Traceback", output.getvalue())


if __name__ == "__main__":
    unittest.main()
