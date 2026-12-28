import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib

import gallery_fixture as g


class GalleryFixtures(unittest.TestCase):
    def test_only_synthetic_rgb_pixels_and_no_metadata(self):
        with TemporaryDirectory() as temp:
            target = Path(temp) / 'synthetic'
            g.create(target)
            files = sorted(target.iterdir())
            self.assertEqual([f.name for f in files], ['synthetic-coral.png', 'synthetic-teal.png'])
            payloads = []
            for f in files:
                data = f.read_bytes()
                self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
                offset, names = 8, []
                while offset < len(data):
                    n, = struct.unpack('>I', data[offset:offset+4])
                    name, value = data[offset+4:offset+8], data[offset+8:offset+8+n]
                    crc, = struct.unpack('>I', data[offset+8+n:offset+12+n])
                    self.assertEqual(crc, zlib.crc32(name+value))
                    names.append(name)
                    if name == b'IHDR':
                        self.assertEqual(struct.unpack('>IIBBBBB', value), (64,64,8,2,0,0,0))
                    if name == b'IDAT':
                        pixels = zlib.decompress(value)
                        self.assertEqual(len(pixels), 64 * (1 + 64*3))
                        payloads.append(pixels)
                    offset += 12+n
                self.assertEqual(offset, len(data))
                self.assertEqual(names, [b'IHDR', b'IDAT', b'IEND'])
            self.assertNotEqual(*payloads)
            before = [f.read_bytes() for f in files]
            with self.assertRaises(FileExistsError):
                g.create(target)
            self.assertEqual(before, [f.read_bytes() for f in files])


if __name__ == '__main__':
    unittest.main()
