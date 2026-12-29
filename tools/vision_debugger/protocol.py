"""S01 USB Serial/JTAG framing and payload validation."""

import base64
import binascii
import json
import math

import cv2
import numpy as np


PREFIX = b"@PETFRAME@"
MAX_LINE = 384 * 1024
MEMORY_FIELDS = ("internal_free", "internal_min", "internal_largest", "psram_free")


class PacketError(ValueError):
    """Validation category for machine-readable receiver statistics."""

    def __init__(self, category, message):
        super().__init__(message)
        self.category = category


def require(condition, message, category="invalid_metadata"):
    if not condition:
        raise PacketError(category, message)


def in_range(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def validate_metadata(meta):
    require(isinstance(meta, dict) and meta.get("type") == "pet_frame"
            and meta.get("transport") == "usb-jtag-v1", "packet type or transport")
    for key in ("frame", "boot_id", *MEMORY_FIELDS):
        require(type(meta.get(key)) is int and 0 <= meta[key] <= 0xFFFFFFFF, key)
    width, height = meta.get("width"), meta.get("height")
    require(type(width) is int and type(height) is int and (width, height) == (320, 240),
            "metadata dimensions", "size_mismatch")
    for key in ("cat_ms", "dog_ms"):
        require(in_range(meta.get(key), 0, math.inf) and math.isfinite(meta[key]), key)

    detections = meta.get("detections")
    require(isinstance(detections, list), "detections")
    for item in detections:
        require(isinstance(item, dict) and item.get("class") in ("cat", "dog")
                and in_range(item.get("score"), 0, 1), "detection class or score")
        box = item.get("box")
        require(isinstance(box, list) and len(box) == 4
                and all(type(coord) is int for coord in box), "detection box")
        x1, y1, x2, y2 = box
        require(0 <= x1 <= x2 < width and 0 <= y1 <= y2 < height, "box bounds")

    return meta


def decode_jpeg(meta, jpeg):
    width, height = meta["width"], meta["height"]
    require(len(jpeg) <= 256 * 1024 and jpeg.startswith(b"\xff\xd8")
            and jpeg.endswith(b"\xff\xd9"), "JPEG markers or size", "jpeg_decode_failed")
    image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8),
                         cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    require(image is not None, "decoded dimensions", "jpeg_decode_failed")
    require(image.shape[:2] == (height, width), "decoded dimensions", "size_mismatch")
    return image


def decode_frame(payload):
    meta = validate_metadata(json.loads(payload))
    encoded = meta.pop("jpeg", None)
    require(isinstance(encoded, str), "jpeg field", "invalid_base64")
    try:
        jpeg = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise PacketError("invalid_base64", "invalid Base64") from exc
    require(base64.b64encode(jpeg).decode("ascii") == encoded,
            "noncanonical Base64", "invalid_base64")
    return meta, jpeg, decode_jpeg(meta, jpeg)


def decode_packet(payload):
    meta, jpeg, _ = decode_frame(payload)
    return meta, jpeg


class Framer:
    """Bound line storage and resume at LF after oversized input."""

    def __init__(self):
        self.pending = bytearray()
        self.discard = False

    def feed(self, data):
        parts = data.split(b"\n")
        for index, part in enumerate(parts):
            complete = index < len(parts) - 1
            if not self.discard:
                self.pending.extend(part)
                if len(self.pending) > MAX_LINE:
                    if PREFIX in self.pending:
                        yield None
                    self.pending.clear()
                    self.discard = True
                elif complete:
                    offset = self.pending.find(PREFIX)
                    if offset >= 0:
                        yield bytes(self.pending[offset + len(PREFIX):])
                    self.pending.clear()
            if complete:
                self.discard = False
