"""The code that pairs two laptops. The main laptop makes it up, and the user types it on the second one."""
import hashlib
import secrets

# Without I, L, O and U, because people mix them up with other letters
LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
LENGTH = 12


def new_code():
    """A random code, for example K7QM-2XRD-9HTB."""
    letters = "".join(secrets.choice(LETTERS) for _ in range(LENGTH))
    return "-".join(letters[at:at + 4] for at in range(0, LENGTH, 4))


def key_from(code):
    """The secret key that belongs to a code, or None when this is not a complete code."""
    # Small letters, spaces and the usual mix-ups are fine
    letters = code.upper().translate(str.maketrans("OIL", "011", "- "))
    if len(letters) != LENGTH or set(letters) - set(LETTERS):
        return None

    # KEEP these numbers the same on both laptops, or the same code gives two different keys.
    # They make every try slow, so nobody can guess a code by trying them all.
    return hashlib.scrypt(letters.encode(), salt=b"laptop-second-screen", n=2**15, r=8, p=1, maxmem=2**26, dklen=32)
