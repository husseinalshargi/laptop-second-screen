"""Works around a fault in Intel's encoder that puts pink blocks on the second screen."""


def hidden_rows(height):
    """How many extra rows the encoder needs at the top, and again at the bottom.

    KEEP these. The encoder damages full colour pictures when their height is not a multiple of 16.
    Pink blocks then appear at the top and follow the mouse.
    """
    return (-height % 16) // 2


def hide_rows(data, rows):
    """Tells the second laptop not to show the extra rows of this picture. Raises ValueError for an unknown header."""
    # Find the header that holds the size (called SPS). It starts after these four bytes.
    start = data.find(b"\0\0\1\x42")
    if start < 0 or not rows:
        return data
    start += 3

    # It ends where the next part starts
    end = data.find(b"\0\0\1", start)
    end = len(data) if end < 0 else end - (data[end - 1] == 0)
    return data[:start] + _crop(data[start:end], rows) + data[end:]


def _crop(header, rows):
    """Writes the hidden rows into the header. The H.265 standard describes it in section 7.3.2.2."""
    # Work on single bits. The standard adds a 3 after two zero bytes, so take those out first.
    bits = "".join(f"{byte:08b}" for byte in header[2:].replace(b"\0\0\3", b"\0\0"))

    # Remove the mark at the end
    bits = bits.rstrip("0")[:-1]

    # Skip the ids, the profile and the level. They always have the same size.
    at = 8 + 96

    def number():
        """Reads the next number. It has n zeros first, then n + 1 digits."""
        nonlocal at
        zeros = bits.index("1", at) - at
        at += 2 * zeros + 1
        return int(bits[at - zeros - 1:at], 2) - 1

    # Read up to the place that says what to hide: id, colour type, one flag, width and height
    number()
    if bits[4:7] != "000" or number() != 3:
        raise ValueError
    at += 1
    number()
    number()

    # The encoder may already hide something, like a few columns of a 1366 pixel wide screen
    before = at
    at += 1
    left, right, top, bottom = (number(), number(), number(), number()) if bits[before] == "1" else (0, 0, 0, 0)
    hide = "1" + "".join(_as_bits(value) for value in (left, right, top + rows, bottom + rows))
    bits = bits[:before] + hide + bits[at:]

    # Put the end mark back and fill up the last byte
    bits += "1"
    bits += "0" * (-len(bits) % 8)
    return header[:2] + _with_threes(int(bits, 2).to_bytes(len(bits) // 8))


def _as_bits(number):
    """The opposite of number() above."""
    digits = f"{number + 1:b}"
    return "0" * (len(digits) - 1) + digits


def _with_threes(data):
    """Puts a 3 after two zero bytes, where the standard wants it."""
    result, zeros = bytearray(), 0
    for byte in data:
        if zeros >= 2 and byte <= 3:
            result.append(3)
            zeros = 0
        result.append(byte)
        zeros = zeros + 1 if byte == 0 else 0
    return bytes(result)
