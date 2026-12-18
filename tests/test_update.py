"""The next launch may only observe a fully validated application."""

from pathlib import Path
from subprocess import CalledProcessError
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from filelock import FileLock, Timeout

from a13n_desktop.update import remove_unused, update


class UpdateTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.marker = self.root / "active"
        self.original = uuid4().hex
        (self.root / self.original).mkdir()
        self.marker.write_text(self.original)
        self.runtime = SimpleNamespace(
            root=self.root, generation=self.original, selected=self.marker.read_text,
        )

    def test_failed_validation_leaves_current_environment_and_allows_retry(self):
        def prepare(runtime, stage):
            stage.mkdir()
            self.assertEqual(runtime.selected(), self.original)
            raise CalledProcessError(1, "check")

        with patch("a13n_desktop.update.prepare", side_effect=prepare):
            with self.assertRaises(CalledProcessError):
                update(self.runtime)
        self.assertEqual(self.runtime.selected(), self.original)
        self.assertEqual([p.name for p in self.root.iterdir() if p.is_dir()], [self.original])

        with patch("a13n_desktop.update.prepare", return_value="Desktop 1") as retry:
            update(self.runtime)
            self.assertEqual(self.runtime.selected(), retry.call_args.args[1].name)
            self.assertIn("Restart", update(self.runtime))
            retry.assert_called_once()

    def test_concurrent_update_cannot_write_the_marker(self):
        with FileLock(self.root / "update.lock"):
            with self.assertRaises(Timeout):
                update(self.runtime)
        self.assertEqual(self.runtime.selected(), self.original)

    def test_cleanup_keeps_other_profiles_running(self):
        old = self.root / uuid4().hex
        old.mkdir()
        with FileLock(old / "use-123.lock"):
            remove_unused(self.runtime)
            self.assertTrue(old.exists())
        remove_unused(self.runtime)
        self.assertFalse(old.exists())
        self.assertTrue((self.root / self.original).exists())
