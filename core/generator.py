"""Secure password generation (shared by TUI/GUI frontends).

Uses :mod:`secrets` (backed by the OS CSPRNG) — never :mod:`random`.
No UI imports, so this module stays easily unit-testable.
"""
import secrets
import string

# Symbols chosen to be safe to paste into most fields (no quotes/backslash
# confusion, no whitespace).
SYMBOLS = "!@#$%^&*()-_=+[]{};:,.<>?/~"


def generate_password(
    length: int = 20,
    upper: bool = True,
    lower: bool = True,
    digits: bool = True,
    symbols: bool = True,
) -> str:
    """Return a cryptographically secure random password.

    Guarantees at least one character from each enabled character set.

    Raises:
        ValueError: if no character set is enabled, ``length`` is < 1, or
            ``length`` is smaller than the number of enabled sets.
    """
    sets: list[str] = []
    if upper:
        sets.append(string.ascii_uppercase)
    if lower:
        sets.append(string.ascii_lowercase)
    if digits:
        sets.append(string.digits)
    if symbols:
        sets.append(SYMBOLS)

    if not sets:
        raise ValueError("Select at least one character set.")
    if length < 1:
        raise ValueError("Length must be at least 1.")
    if length < len(sets):
        raise ValueError(
            f"Length ({length}) must be at least {len(sets)} to include "
            "one character from each selected set."
        )

    alphabet = "".join(sets)

    # One guaranteed character per enabled set, then fill the rest
    # from the combined alphabet.
    chars: list[str] = [secrets.choice(s) for s in sets]
    chars.extend(secrets.choice(alphabet) for _ in range(length - len(sets)))

    # Fisher-Yates shuffle driven by the CSPRNG so the guaranteed
    # characters are not predictably positioned at the front.
    for i in range(len(chars) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        chars[i], chars[j] = chars[j], chars[i]

    return "".join(chars)
