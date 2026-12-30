import gzip
import json

COMPRESSION_LEVEL = 6


def encode(trace: list[list[int]]) -> bytes:
    raw = json.dumps(trace, separators=(",", ":")).encode("utf-8")
    return gzip.compress(raw, compresslevel=COMPRESSION_LEVEL)


def decode(blob: bytes | None) -> list[list[int]]:
    if not blob:
        return []
    if blob[:2] == b"\x1f\x8b":
        blob = gzip.decompress(blob)
    return json.loads(blob.decode("utf-8"))


def raw_size(trace: list[list[int]]) -> int:
    return len(json.dumps(trace, separators=(",", ":")).encode("utf-8"))


def summarise(trace: list[list[int]], blob: bytes) -> dict:
    raw = raw_size(trace)
    return {
        "ticks": len(trace),
        "raw_bytes": raw,
        "stored_bytes": len(blob),
        "compression_ratio": round(raw / len(blob), 1) if blob else None,
    }
