VERSION = "0.5.2"
TITLE = "蘇清 · 僵毁物资雷达"

# Explicit reader formats, not a range. An unverified build must stay visible.
LEGACY = (42, 22, 2)
CURRENT = (42, 23, 0)
FORMATS = {249: LEGACY, 250: LEGACY, 251: LEGACY, 253: CURRENT}


def matching_target(aux, versions):
    """Pick a resource branch per snapshot, including maps upgraded in place."""
    candidates = set(versions)
    header = aux.get("map_ver.bin")
    if header and len(header) >= 8:
        length = int.from_bytes(header[4:8], "big")
        if 0 < length <= 50000 and 8 + 2 * length <= len(header):
            candidates.add(int.from_bytes(header[:4], "big"))
    # Some server exports lack map_ver.bin and contain only older chunks.
    for name, magic, minimum in (
        ("map_meta.bin", b"META", 24),
        ("map_worldgen.bin", b"WGEN", 26),
        ("map_basements.bin", b"BSMT", 20),
    ):
        data = aux.get(name)
        if data and len(data) >= minimum and data.startswith(magic):
            candidates.add(int.from_bytes(data[4:8], "big"))
    return max((FORMATS[v] for v in candidates if v in FORMATS), default=LEGACY)
