import base64
import hashlib
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.build_portable import archive_tree, defer_qwen_japanese_tokenizer


class PackagingTests(unittest.TestCase):
    def test_qwen_recognition_import_does_not_load_japanese_tokenizer(self):
        with tempfile.TemporaryDirectory() as directory:
            packages = Path(directory)
            relative = "qwen_asr/inference/qwen3_forced_aligner.py"
            aligner = packages / relative
            aligner.parent.mkdir(parents=True)
            aligner.write_bytes(
                b"\nimport nagisa\n\nclass Aligner:\n"
                b"    def tokenize_japanese(self, text):\n"
                b"        words = nagisa.tagging(text).words\n"
                b"        return words\n"
            )
            record = packages / "qwen_asr-0.0.6.dist-info" / "RECORD"
            record.parent.mkdir()
            record.write_text(f"{relative},sha256=old,1\n", encoding="utf-8")

            defer_qwen_japanese_tokenizer(packages)

            patched = aligner.read_bytes()
            checksum = base64.urlsafe_b64encode(hashlib.sha256(patched).digest()).decode().rstrip("=")
            self.assertEqual(record.read_text(encoding="utf-8"), f"{relative},sha256={checksum},{len(patched)}\n")
            namespace = {}
            with patch.dict(sys.modules, {"nagisa": None}):
                exec(compile(patched, str(aligner), "exec"), namespace)
                with self.assertRaises(ModuleNotFoundError):
                    namespace["Aligner"]().tokenize_japanese("test")
            tokenizer = SimpleNamespace(tagging=lambda text: SimpleNamespace(words=[text]))
            with patch.dict(sys.modules, {"nagisa": tokenizer}):
                self.assertEqual(namespace["Aligner"]().tokenize_japanese("test"), ["test"])

    def test_old_license_timestamp_preserves_file_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'runtime'
            root.mkdir()
            notice = root / 'LICENSE.txt'
            notice.write_bytes(b'upstream notice')
            os.utime(notice, (0, 0))
            archive = Path(directory) / 'runtime.zip'
            archive_tree(root, archive)
            with zipfile.ZipFile(archive) as bundle:
                self.assertEqual(bundle.read('runtime/LICENSE.txt'), b'upstream notice')
