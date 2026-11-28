"""Unit tests for tools/package_release.py."""

from __future__ import annotations

import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

import package_release as pr


def _fake_esp_image(*, app: bool, size: int, chip_id: int = pr.CHIP_ID_ESP32C6) -> bytes:
    buf = bytearray(size)
    buf[0] = pr.IMAGE_MAGIC
    struct.pack_into("<H", buf, 12, chip_id)
    if app:
        struct.pack_into("<I", buf, 0x20, pr.APP_DESC_MAGIC)
    return bytes(buf)


def _make_fake_hardware_dir(root: Path) -> None:
    (root / "README.md").write_text(
        "![Front](enclosure/renders/front.png)\n"
        "![Box](box_enclosure/renders/box_front.png)\n"
        "![Reader](accessories/dial_reader/renders/dial_reader_exploded.png)\n",
        encoding="utf-8",
    )
    for name in ("assembly_parts.csv", "order_elsewhere.csv", "order_lcsc.csv"):
        (root / name).write_text("col\nval\n", encoding="utf-8")
    for board in ("main", "ui", "panel", "reader"):
        d = root / board
        d.mkdir(parents=True)
        (d / f"{board}_gerbers.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)
        (d / f"{board}.kicad_pcb").write_text("(kicad_pcb)\n", encoding="utf-8")
    (root / "panel" / "panel.kicad_prl").write_text("{}\n", encoding="utf-8")
    (root / "enclosure" / "renders").mkdir(parents=True)
    (root / "enclosure" / "base.stl").write_bytes(b"solid base\nendsolid\n")
    (root / "enclosure" / "renders" / "front.png").write_bytes(b"\x89PNG")
    (root / "box_enclosure" / "renders").mkdir(parents=True)
    (root / "box_enclosure" / "box_base.stl").write_bytes(b"solid box\nendsolid\n")
    (root / "box_enclosure" / "renders" / "box_front.png").write_bytes(b"\x89PNG")
    (root / "accessories" / "dial_reader" / "renders").mkdir(parents=True)
    (root / "accessories" / "dial_reader" / "dial_reader_lid.stl").write_bytes(b"solid lid\nendsolid\n")
    (root / "accessories" / "dial_reader" / "renders" / "dial_reader_exploded.png").write_bytes(b"\x89PNG")
    (root / ".DS_Store").write_bytes(b"junk")


class PackageReleaseTests(unittest.TestCase):
    def test_packages_minimal_assets_deterministically_and_verifies_checksums(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_dir = root / "build"
            build_dir.mkdir()
            (build_dir / "firmware.bin").write_bytes(_fake_esp_image(app=True, size=256))
            (build_dir / "firmware.factory.bin").write_bytes(_fake_esp_image(app=False, size=512))
            hw_dir = root / "hw"
            hw_dir.mkdir()
            _make_fake_hardware_dir(hw_dir)

            out1 = root / "dist1"
            out2 = root / "dist2"
            body = root / "body.md"
            pr.package_release(build_dir=build_dir, hardware_dir=hw_dir, out_dir=out1, body_out=body)
            pr.package_release(build_dir=build_dir, hardware_dir=hw_dir, out_dir=out2)

            expected = {pr.OTA_BIN_NAME, pr.USB_BIN_NAME, pr.HARDWARE_ZIP_NAME, pr.CHECKSUMS_NAME}
            self.assertEqual({p.name for p in out1.iterdir()}, expected)
            self.assertEqual(
                (out1 / pr.HARDWARE_ZIP_NAME).read_bytes(),
                (out2 / pr.HARDWARE_ZIP_NAME).read_bytes(),
            )
            self.assertEqual(
                (out1 / pr.CHECKSUMS_NAME).read_text(encoding="utf-8"),
                (out2 / pr.CHECKSUMS_NAME).read_text(encoding="utf-8"),
            )

            with zipfile.ZipFile(out1 / pr.HARDWARE_ZIP_NAME) as zf:
                names = set(zf.namelist())
                self.assertIn("boards/main/main_gerbers.zip", names)
                self.assertIn("boards/panel/panel_gerbers.zip", names)
                self.assertIn("enclosure/din/base.stl", names)
                self.assertIn("enclosure/box/box_base.stl", names)
                self.assertIn("enclosure/accessories/dial_reader/dial_reader_lid.stl", names)
                self.assertNotIn("boards/panel/panel.kicad_prl", names)
                self.assertNotIn(".DS_Store", names)
                readme = zf.read("README.md").decode("utf-8")
                self.assertIn("(enclosure/din/renders/front.png)", readme)
                self.assertIn("(enclosure/box/renders/box_front.png)", readme)
                self.assertIn("(enclosure/accessories/dial_reader/renders/dial_reader_exploded.png)", readme)

            body_text = body.read_text(encoding="utf-8")
            self.assertIn("| File | Use |", body_text)
            for asset in (*pr.RELEASE_ASSETS, pr.CHECKSUMS_NAME):
                self.assertIn(f"`{asset}`", body_text)

    def test_rejects_swapped_firmware_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ota = root / "firmware.bin"
            usb = root / "firmware.factory.bin"
            ota.write_bytes(_fake_esp_image(app=False, size=256))
            usb.write_bytes(_fake_esp_image(app=True, size=512))
            with self.assertRaises(ValueError):
                pr.validate_firmware_images(ota, usb)

    def test_rejects_forbidden_developer_files_in_hardware_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hw_dir = root / "hw"
            hw_dir.mkdir()
            _make_fake_hardware_dir(hw_dir)
            (hw_dir / "main" / "helper.py").write_text("print(1)\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                pr.build_hardware_zip(hw_dir, root / "out.zip")

    def test_rejects_unmapped_top_level_hardware_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hw_dir = root / "hw"
            hw_dir.mkdir()
            _make_fake_hardware_dir(hw_dir)
            (hw_dir / "mystery_board").mkdir()
            (hw_dir / "mystery_board" / "a.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(ValueError):
                pr.build_hardware_zip(hw_dir, root / "out.zip")

    def test_committed_hardware_v1_tree_packages_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / pr.HARDWARE_ZIP_NAME
            count = pr.build_hardware_zip(pr.REPO / "hardware/releases/v1", zip_path)
            self.assertGreater(count, 50)
            with zipfile.ZipFile(zip_path) as zf:
                names = set(zf.namelist())
                for expected in (
                    "README.md",
                    "assembly_parts.csv",
                    "order_lcsc.csv",
                    "order_elsewhere.csv",
                    "boards/main/main_gerbers.zip",
                    "boards/ui/ui_gerbers.zip",
                    "boards/panel/panel_gerbers.zip",
                    "boards/reader/reader_gerbers.zip",
                    "enclosure/din/base.stl",
                    "enclosure/box/box_base.stl",
                    "enclosure/accessories/dial_reader/dial_reader_carrier.stl",
                    "enclosure/accessories/distance_sensor_pod/distance_pod_base.stl",
                    "enclosure/accessories/radiation_duct/cajoe_box_base.stl",
                ):
                    self.assertIn(expected, names)
                for name in names:
                    self.assertNotIn(Path(name).suffix.lower(), pr.FORBIDDEN_SUFFIXES)
                    self.assertNotIn(Path(name).suffix.lower(), pr.IGNORED_SUFFIXES)


if __name__ == "__main__":
    unittest.main()
