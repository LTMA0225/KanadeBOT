import asyncio
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app.vision import fetch_image


class VisionLocalTest(unittest.IsolatedAsyncioTestCase):
    async def test_local_file_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pixel.png"
            Image.new("RGB", (12, 12), (255, 0, 0)).save(path)
            for item in ({"file": str(path)}, {"path": str(path)}, {"url": str(path)}, {"file": path.as_uri()}):
                blob, mime = await fetch_image(item)
                self.assertGreater(len(blob), 0)
                self.assertEqual(mime, "image/png")

    async def test_missing_local_path_returns_none(self):
        self.assertIsNone(await fetch_image({"file": r"C:\no\such\image.png"}))


if __name__ == "__main__":
    unittest.main()