"""Installer integration checks; supply the supported original external binary."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import fix_photo_memory as fix

LOADER = """let engineWasm='/game.movie.wasm';
engineWasm += '?existing=1';
const B='';
const fetchWasm = async () => { return fetch(B + engineWasm); };
"""


class LoaderTests(unittest.TestCase):
    def test_active_fetch_preserves_existing_query_and_is_idempotent(self):
        patched = fix.patch_loader(LOADER)
        self.assertEqual(fix.patch_loader(patched), patched)
        result = subprocess.run(["node", "-e", patched + """
global.fetch=(url)=>{if(url!='/game.movie.wasm?existing=1&photo=memory-pointer-v1')throw Error(url)};
fetchWasm().catch(e=>{console.error(e);process.exitCode=1});
"""], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_unknown_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            fix.patch_binary(b"unrecognized build")
        with self.assertRaises(ValueError):
            fix.patch_loader("const engineWasm='unknown';")


@unittest.skipUnless(os.environ.get("GTA_PHOTO_ORIGINAL_WASM"),
                     "Set GTA_PHOTO_ORIGINAL_WASM to the supported original game.movie.wasm")
class BinaryIntegrationTests(unittest.TestCase):
    def test_original_install_backup_repeat_and_failure(self):
        original = Path(os.environ["GTA_PHOTO_ORIGINAL_WASM"]).read_bytes()
        self.assertEqual(hashlib.sha256(original).hexdigest(), fix.ORIGINAL_SHA)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wasm = root / "game.movie.wasm"
            loader = root / "loader.movie.js"
            wasm.write_bytes(original)
            loader.write_text(LOADER)
            command = [sys.executable, str(Path(fix.__file__)), str(root)]
            subprocess.run(command, check=True)
            self.assertEqual(wasm.read_bytes(), original)
            self.assertFalse((root / "game.movie.wasm.before-photo-fix").exists())
            subprocess.run(command + ["--apply"], check=True)
            corrected = wasm.read_bytes()
            self.assertEqual(len(corrected), len(original) + 31)
            self.assertEqual((root / "game.movie.wasm.before-photo-fix").read_bytes(), original)
            subprocess.run(command + ["--apply"], check=True)
            self.assertEqual(wasm.read_bytes(), corrected)
            self.assertEqual((root / "game.movie.wasm.before-photo-fix").read_bytes(), original)
            # An unsupported loader must prevent any binary write.
            wasm.write_bytes(original)
            loader.write_text("unsupported")
            result = subprocess.run(command + ["--apply"], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(wasm.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
