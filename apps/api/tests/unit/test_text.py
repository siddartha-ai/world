import pytest

from worldnexus.core.text import clean_line


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("San\u0091a\u0092, Yemen", "San\u2018a\u2019, Yemen"),  # as GDELT sends Sana'a
        ("Prices rise \u0096 again", "Prices rise \u2013 again"),
        ("a\u0081b", "ab"),  # no meaning in Windows-1252
        ("two\n lines\tand\u0000 a null", "two lines and a null"),
        ("S\u00e3o Paulo \u6771\u4eac", "S\u00e3o Paulo \u6771\u4eac"),
    ],
)
def test_clean_line(raw: str, expected: str) -> None:
    assert clean_line(raw) == expected
