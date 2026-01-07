"""Callback data packer/unpacker for Telegram inline buttons."""

from __future__ import annotations

from typing import Dict, Optional
from urllib.parse import quote, unquote

# Simple and compact callback data packer/unpacker.
# Format: "<prefix>|k1=v1;k2=v2". Total length <= 64 bytes for Telegram.
# Keys are sorted for stable output.


def pack(data: Dict[str, str] | None = None, prefix: Optional[str] = None) -> str:
    """Pack data dictionary into callback string.
    
    Args:
        data: Key-value pairs to pack.
        prefix: Optional prefix for callback.
        
    Returns:
        Packed callback string.
    """
    parts: list[str] = []
    if prefix:
        parts.append(prefix)
    if data:
        items = [f"{quote(str(k))}={quote(str(v))}" for k, v in sorted(data.items())]
        parts.append(";".join(items))
    return "|".join(parts)


def unpack(cb: str) -> tuple[Optional[str], Dict[str, str]]:
    """Unpack callback string into prefix and data dictionary.
    
    Args:
        cb: Callback string to unpack.
        
    Returns:
        Tuple of (prefix, data_dict).
    """
    prefix: Optional[str] = None
    payload = {}
    if "|" in cb:
        prefix, rest = cb.split("|", 1)
    else:
        # No prefix, entire string is payload
        rest = cb
    if rest:
        for pair in rest.split(";"):
            if not pair:
                continue
            if "=" not in pair:
                continue
            k, v = pair.split("=", 1)
            payload[unquote(k)] = unquote(v)
    return prefix, payload
