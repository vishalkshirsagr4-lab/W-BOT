import pytest

from app.services.legacy_features import safe_calculate, convert_units


def test_safe_calculator_handles_arithmetic():
    assert safe_calculate("(12 + 8) * 3") == 60
    assert safe_calculate("2 ** 3") == 8


@pytest.mark.parametrize("expression", [
    "__import__('os').system('echo unsafe')",
    "open('/etc/passwd').read()",
    "1 ** 100",
    "1 / 0",
])
def test_safe_calculator_rejects_unsafe_or_invalid_input(expression):
    with pytest.raises((ValueError, ZeroDivisionError)):
        safe_calculate(expression)


def test_unit_conversion():
    assert round(convert_units(10, "km", "mi"), 3) == 6.214
    assert convert_units(0, "c", "f") == 32


def test_unknown_conversion_is_rejected():
    with pytest.raises(ValueError):
        convert_units(1, "km", "kg")
