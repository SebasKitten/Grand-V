"""Apply the verified photo corrections to external build 8b0b5899ed assets."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

ORIGINAL_SHA = "83ad6a946e9501f53f845e5a7ad9e7c9619867acaf005dbbd774bd9ced73cd21"
DIAGNOSTIC_SHA = "e97f96b077b4b9ae72003e5c512a72b81f83fb95544ddf636f3c512d72f24329"
RESIZED_SHA = "31c361b42e0c6d693aff89e29e282d9d99b03cb22c6d0fb1d69489b33ca8b133"
FIXED_SHA = "baf73b4214e32cc3dd221d732ed053f6a7786fe99ccee74423c39da704c072f2"
FIXED_ORIGINAL_SHA = "d619757f1c92dfbbf87f5b40a73ef69fc1c92dbeb177154b63bc3587af9efe68"
PREFIX = bytes.fromhex("20002d000041304620002d000141207241f80046710440200042027c21000b")
PARSER_START = 2009413
RESIZE_START, RESIZE_END = 0x19eb651, 0x19eb672
RESIZE = bytes.fromhex("2001420052210c200710ebe1022100200b2102")
RESIZE += b"\x01" * (RESIZE_END - RESIZE_START - len(RESIZE))
MARKER = "photo=memory-pointer-v1"


def leb(data, position):
    value = shift = 0
    while shift < 35:
        byte = data[position]
        position += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, position
        shift += 7
    raise ValueError("Invalid section length")


def uleb(value):
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    return bytes(result + bytes([value]))


def patch_binary(data):
    digest = hashlib.sha256(data).hexdigest()
    if digest in (FIXED_SHA, FIXED_ORIGINAL_SHA):
        return data
    if digest not in (ORIGINAL_SHA, DIAGNOSTIC_SHA, RESIZED_SHA):
        raise ValueError("Unsupported binary SHA-256: " + digest)
    # Refresh the post-allocation destination/capacity before inserting bytes,
    # while the original build's absolute offsets still apply.
    data = data[:RESIZE_START] + RESIZE + data[RESIZE_END:]
    position = 8
    while data[position] != 10:
        length, start = leb(data, position + 1)
        position = start + length
    length, start = leb(data, position + 1)
    end = start + length
    count, cursor = leb(data, start)
    bodies = []
    found = False
    for _ in range(count):
        size, body_start = leb(data, cursor)
        body = data[body_start:body_start + size]
        cursor = body_start + size
        if body_start == PARSER_START:
            if size != 390 or body[33:35] != b"\x03\x40":
                raise ValueError("Unexpected memory-device parser")
            body = body[:33] + PREFIX + body[33:]
            found = True
        bodies.append(uleb(len(body)) + body)
    if not found or cursor != end:
        raise ValueError("Memory-device parser not found")
    content = uleb(count) + b"".join(bodies)
    return data[:position] + b"\x0a" + uleb(len(content)) + content + data[end:]


def patch_loader(text):
    if MARKER in text:
        return text
    anchor = "const fetchWasm = async () => {"
    if text.count(anchor) != 1 or "fetch(B + engineWasm" not in text:
        raise ValueError("Unsupported loader: cannot locate active Wasm fetch")
    return text.replace(anchor,
        "engineWasm += (engineWasm.includes('?') ? '&' : '?') + '" + MARKER + "';\n"
        "       " + anchor)


def atomic_write(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".photo-fix-", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(content)
    try:
        os.chmod(temporary, path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_directory", type=Path, help="Directory containing game.movie.wasm and loader.movie.js")
    parser.add_argument("--apply", action="store_true", help="Install after validation; otherwise only check")
    args = parser.parse_args()
    wasm = args.build_directory / "game.movie.wasm"
    loader = args.build_directory / "loader.movie.js"
    before = wasm.read_bytes()
    loader_before = loader.read_bytes()
    candidate = patch_binary(before)
    loader_candidate = patch_loader(loader_before.decode("utf-8")).encode("utf-8")
    subprocess.run(["node", "-e",
        "if(!WebAssembly.validate(require('fs').readFileSync(0)))throw Error('Invalid Wasm')"],
        input=candidate, check=True)
    subprocess.run(["node", "--check"], input=loader_candidate, check=True)
    print("Validated corrected SHA-256:", hashlib.sha256(candidate).hexdigest())
    if args.apply:
        # Refuse to overwrite earlier backups. Prepare both before changing either file.
        for path, content in ((wasm, before), (loader, loader_before)):
            if content != (candidate if path == wasm else loader_candidate):
                backup = path.with_name(path.name + ".before-photo-fix")
                if not backup.exists():
                    with backup.open("xb") as stream:
                        stream.write(content)
        if candidate != before:
            atomic_write(wasm, candidate)
        if loader_candidate != loader_before:
            atomic_write(loader, loader_candidate)
        print("Photo corrections installed. Restart the game to load the corrected module.")


if __name__ == "__main__":
    main()
