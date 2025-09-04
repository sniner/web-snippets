import pytest

from websnippets.utils import safe_int


@pytest.mark.parametrize(
    "text,default,expected",
    [
        ("42", 0, 42),          # normaler String
        ("0", 99, 0),           # Null als String
        (None, 5, 5),           # None -> Default
        ("", 7, 7),             # leerer String -> Default
        ("abc", 3, 3),          # ungültige Zahl -> Default
        ("  123  ", 0, 123),    # Whitespace drumherum
        ("+17", 0, 17),         # explizit positives Vorzeichen
        ("-99", 0, -99),        # negative Zahl
    ],
)
def test_safe_int(text, default, expected):
    assert safe_int(text, default=default) == expected
