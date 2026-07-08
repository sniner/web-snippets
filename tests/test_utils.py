import pytest

from websnippets.utils import safe_int


@pytest.mark.parametrize(
    "text,default,expected",
    [
        ("42", 0, 42),          # regular string
        ("0", 99, 0),           # zero as string
        (None, 5, 5),           # None -> default
        ("", 7, 7),             # empty string -> default
        ("abc", 3, 3),          # invalid number -> default
        ("  123  ", 0, 123),    # surrounding whitespace
        ("+17", 0, 17),         # explicit plus sign
        ("-99", 0, -99),        # negative number
    ],
)
def test_safe_int(text, default, expected):
    assert safe_int(text, default=default) == expected
