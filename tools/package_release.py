"""Package GitHub Release assets for ESP Measurement Platform.

Single shared packager used by CI, the GitHub Release workflow and manual runs:

    python3 tools/package_release.py [--out dist] [--body-out release-body.md]

Writes only the minimal release asset set to --out:
  - firmware.bin                           OTA update image (web UI)
  - firmware-full-usb.bin                  Full USB flash image (offset 0x0)
  - esp-measurement-platform-hardware.zip  Self-contained v1 hardware bundle
  - SHA256SUMS.txt                         SHA-256 checksums of all assets above
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import struct
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

PROJECT_SLUG = "esp-measurement-platform"
HARDWARE_ZIP_NAME = f"{PROJECT_SLUG}-hardware.zip"
OTA_BIN_NAME = "firmware.bin"
USB_BIN_NAME = "firmware-full-usb.bin"
CHECKSUMS_NAME = "SHA256SUMS.txt"

RELEASE_ASSETS = (
    OTA_BIN_NAME,
    USB_BIN_NAME,
    HARDWARE_ZIP_NAME,
)

HEADER_BYTES = 0x24
IMAGE_MAGIC = 0xE9
CHIP_ID_ESP32C6 = 0x000D
APP_DESC_MAGIC = 0xABCD5432

ZIP_FIXED_TIME = (2020, 1, 1, 0, 0, 0)

IGNORED_NAMES = frozenset({".DS_Store", "Thumbs.db", "__pycache__"})
IGNORED_SUFFIXES = frozenset({".kicad_prl", ".pyc"})
FORBIDDEN_SUFFIXES = frozenset({
    ".py", ".sh", ".mjs", ".elf", ".map", ".lpf", ".exe", ".so", ".dylib", ".a", ".o",
})

HARDWARE_ROOT_FILES = (
    "README.md",
    "assembly_parts.csv",
    "order_elsewhere.csv",
    "order_lcsc.csv",
)

HARDWARE_DIR_MAP = {
    "main": "boards/main",
    "ui": "boards/ui",
    "panel": "boards/panel",
    "reader": "boards/reader",
    "enclosure": "enclosure/din",
    "box_enclosure": "enclosure/box",
    "accessories": "enclosure/accessories",
}

README_LINK_REWRITES = (
    ("(enclosure/", "(enclosure/din/"),
    ("(box_enclosure/", "(enclosure/box/"),
    ("(accessories/", "(enclosure/accessories/"),
)


def classify_firmware(header: bytes) -> str:
    if len(header) < HEADER_BYTES or header[0] != IMAGE_MAGIC:
        return "NOT_FIRMWARE"
    chip_id = struct.unpack_from("<H", header, 12)[0]
    if chip_id != CHIP_ID_ESP32C6:
        return "WRONG_CHIP"
    desc_magic = struct.unpack_from("<I", header, 0x20)[0]
    return "APP" if desc_magic == APP_DESC_MAGIC else "FULL_FLASH_IMAGE"


def validate_firmware_images(ota_src: Path, usb_src: Path) -> None:
    for label, path, expected in (
        ("OTA image", ota_src, "APP"),
        ("Full USB image", usb_src, "FULL_FLASH_IMAGE"),
    ):
        if not path.is_file():
            raise FileNotFoundError(f"{label} not found: {path}")
        with path.open("rb") as f:
            kind = classify_firmware(f.read(HEADER_BYTES))
        if kind != expected:
            raise ValueError(f"{label} ({path}) classified as {kind}, expected {expected}")
    if usb_src.stat().st_size <= ota_src.stat().st_size:
        raise ValueError(
            f"Full USB image ({usb_src.stat().st_size} B) must be larger than "
            f"OTA image ({ota_src.stat().st_size} B)"
        )


def _is_ignored(path: Path) -> bool:
    return path.name in IGNORED_NAMES or path.suffix.lower() in IGNORED_SUFFIXES


def _check_not_forbidden(path: Path) -> None:
    suffix = path.suffix.lower()
    if suffix in FORBIDDEN_SUFFIXES:
        raise ValueError(f"Refusing to package developer/intermediate file: {path}")


def _rewrite_readme(text: str) -> str:
    for old, new in README_LINK_REWRITES:
        text = text.replace(old, new)
    return text


def _collect_hardware_entries(hardware_dir: Path) -> list[tuple[str, Path]]:
    if not hardware_dir.is_dir():
        raise FileNotFoundError(f"Hardware release directory not found: {hardware_dir}")

    known_entries = set(HARDWARE_ROOT_FILES) | set(HARDWARE_DIR_MAP)
    for child in sorted(hardware_dir.iterdir()):
        if _is_ignored(child):
            continue
        if child.name not in known_entries:
            raise ValueError(
                f"Unmapped entry in {hardware_dir}: {child.name} "
                "(add it to HARDWARE_DIR_MAP or HARDWARE_ROOT_FILES)"
            )

    entries: list[tuple[str, Path]] = []
    for name in HARDWARE_ROOT_FILES:
        src = hardware_dir / name
        if not src.is_file() or src.stat().st_size == 0:
            raise FileNotFoundError(f"Required hardware release file missing or empty: {src}")
        _check_not_forbidden(src)
        entries.append((name, src))

    for src_name, dst_prefix in sorted(HARDWARE_DIR_MAP.items()):
        src_dir = hardware_dir / src_name
        if not src_dir.is_dir():
            raise FileNotFoundError(f"Required hardware release folder missing: {src_dir}")
        count = 0
        for path in sorted(src_dir.rglob("*")):
            if any(_is_ignored(part) for part in path.relative_to(src_dir).parents) or _is_ignored(path):
                continue
            if not path.is_file():
                continue
            _check_not_forbidden(path)
            rel = path.relative_to(src_dir).as_posix()
            entries.append((f"{dst_prefix}/{rel}", path))
            count += 1
        if count == 0:
            raise ValueError(f"Hardware release folder contains no files: {src_dir}")

    entries.sort(key=lambda item: item[0])
    return entries


def build_hardware_zip(hardware_dir: Path, zip_path: Path) -> int:
    entries = _collect_hardware_entries(hardware_dir)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = zip_path.with_suffix(".zip.tmp")
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for arcname, src in entries:
                info = zipfile.ZipInfo(arcname, date_time=ZIP_FIXED_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                if arcname == "README.md":
                    data = _rewrite_readme(src.read_text(encoding="utf-8")).encode("utf-8")
                else:
                    data = src.read_bytes()
                zf.writestr(info, data)
        os.replace(tmp_path, zip_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()
    return len(entries)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def write_checksums(out_dir: Path, asset_names: tuple[str, ...] = RELEASE_ASSETS) -> Path:
    lines = [f"{sha256_file(out_dir / name)}  {name}" for name in sorted(asset_names)]
    checksums_path = out_dir / CHECKSUMS_NAME
    checksums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return checksums_path


def verify_checksums(out_dir: Path, expected_assets: tuple[str, ...] = RELEASE_ASSETS) -> None:
    checksums_path = out_dir / CHECKSUMS_NAME
    if not checksums_path.is_file():
        raise FileNotFoundError(f"Missing checksum file: {checksums_path}")
    seen: list[str] = []
    for raw_line in checksums_path.read_text(encoding="utf-8").splitlines():
        if not raw_line.strip():
            continue
        digest, sep, name = raw_line.partition("  ")
        if not sep or len(digest) != 64:
            raise ValueError(f"Malformed checksum line: {raw_line!r}")
        target = out_dir / name
        if not target.is_file():
            raise FileNotFoundError(f"Checksummed asset missing: {target}")
        actual = sha256_file(target)
        if actual != digest:
            raise ValueError(f"Checksum mismatch for {name}: expected {digest}, got {actual}")
        seen.append(name)
    if sorted(seen) != sorted(expected_assets):
        raise ValueError(
            f"SHA256SUMS.txt asset set mismatch: got {sorted(seen)}, expected {sorted(expected_assets)}"
        )


def release_body() -> str:
    return (
        "| File | Use |\n"
        "|---|---|\n"
        f"| `{OTA_BIN_NAME}` | Update a running device: web UI -> **Device -> Firmware update**. "
        "Settings are kept. |\n"
        f"| `{USB_BIN_NAME}` | Empty or bricked XIAO ESP32-C6 over USB, at offset `0x0`: "
        f"`esptool --chip esp32c6 write-flash 0x0 {USB_BIN_NAME}` or the browser flasher at "
        "https://espressif.github.io/esptool-js/. Erases saved settings. |\n"
        f"| `{HARDWARE_ZIP_NAME}` | Complete v1 hardware manufacturing & assembly bundle: "
        "`boards/` (Gerbers, ODB++, IPC-2581, BOM/CPL, assembly PDFs, KiCad sources for "
        "`main`, `ui`, `panel`, `reader`), `enclosure/` (1-DIN case, wall-mount box and sensor "
        "accessory STLs/STEPs/renders), plus `order_lcsc.csv`, `order_elsewhere.csv`, "
        "`assembly_parts.csv` and `README.md`. |\n"
        f"| `{CHECKSUMS_NAME}` | SHA-256 checksums covering every release file above "
        f"(`sha256sum -c {CHECKSUMS_NAME}`). |\n"
    )


def package_release(
    *,
    build_dir: Path,
    hardware_dir: Path,
    out_dir: Path,
    body_out: Path | None = None,
) -> list[Path]:
    ota_src = build_dir / "firmware.bin"
    usb_src = build_dir / "firmware.factory.bin"
    validate_firmware_images(ota_src, usb_src)

    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ota_src, out_dir / OTA_BIN_NAME)
    shutil.copy2(usb_src, out_dir / USB_BIN_NAME)
    file_count = build_hardware_zip(hardware_dir, out_dir / HARDWARE_ZIP_NAME)
    write_checksums(out_dir, RELEASE_ASSETS)
    verify_checksums(out_dir, RELEASE_ASSETS)

    if body_out is not None:
        body_out.parent.mkdir(parents=True, exist_ok=True)
        body_out.write_text(release_body(), encoding="utf-8")

    packaged = [out_dir / name for name in (*RELEASE_ASSETS, CHECKSUMS_NAME)]
    print(f"Packaged {len(packaged)} release assets into {out_dir} ({file_count} files in {HARDWARE_ZIP_NAME}):")
    for path in packaged:
        print(f"  {path.name} ({path.stat().st_size:,} bytes)")
    return packaged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--build-dir",
        type=Path,
        default=REPO / ".pio/build/xiao_c6",
        help="PlatformIO build output directory containing firmware.bin and firmware.factory.bin",
    )
    parser.add_argument(
        "--hardware-dir",
        type=Path,
        default=REPO / "hardware/releases/v1",
        help="Committed hardware release directory to bundle",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO / "dist",
        help="Output directory for GitHub Release assets",
    )
    parser.add_argument(
        "--body-out",
        type=Path,
        default=None,
        help="Optional path to write the Markdown release body table",
    )
    args = parser.parse_args(argv)
    package_release(
        build_dir=args.build_dir,
        hardware_dir=args.hardware_dir,
        out_dir=args.out,
        body_out=args.body_out,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
