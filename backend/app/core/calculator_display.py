"""Numeric format shared by the compatibility reader and future calculator display."""
import math


def valid_number(value):
    # Keep even arbitrary-precision integers lossless, with bounded conversion.
    return ((type(value) is int and value.bit_length() <= 4096)
            or (type(value) is float and math.isfinite(value)))
