"""Domain validators — the false-positive gate."""

from __future__ import annotations

import pytest

from phi_pii_profiler import validators as v


@pytest.mark.parametrize("value", ["a@b.com", "first.last+tag@sub.example.org"])
def test_email_valid(value: str) -> None:
    assert v.validate_email_value(value) is True


@pytest.mark.parametrize("value", ["not-an-email", "a@", "@b.com", "a b@c.com", ""])
def test_email_invalid(value: str) -> None:
    assert v.validate_email_value(value) is False


@pytest.mark.parametrize("value", ["+1-415-555-0132", "(415) 555-0132", "4155550132"])
def test_phone_valid(value: str) -> None:
    assert v.validate_phone(value) is True


@pytest.mark.parametrize("value", ["", "abc", "1"])
def test_phone_invalid(value: str) -> None:
    assert v.validate_phone(value) is False


@pytest.mark.parametrize("value", ["536-90-4432", "001019999", "899-99-9999"])
def test_ssn_valid(value: str) -> None:
    assert v.validate_ssn(value) is True


@pytest.mark.parametrize(
    "value",
    [
        "000-00-0000",   # all placeholder
        "666-12-3456",   # area 666
        "900-12-3456",   # area 9xx
        "123-00-6789",   # group 00
        "123-45-0000",   # serial 0000
        "111111111",     # repeated
        "123-45-6789",   # canonical fake / sequential placeholder
        "987654321",     # reverse sequential placeholder
        "12345678",      # too short
        "1234567890",    # too long
        "abcdefghi",
    ],
)
def test_ssn_invalid(value: str) -> None:
    assert v.validate_ssn(value) is False


def test_credit_card_luhn() -> None:
    assert v.validate_credit_card("4111111111111111") is True   # classic Luhn-valid test PAN
    assert v.validate_credit_card("4111 1111 1111 1112") is False
    assert v.validate_credit_card("123") is False               # too short
    assert v.validate_credit_card("41111111111111111111") is False  # too long


def test_routing_number_checksum() -> None:
    assert v.validate_routing_number("021000021") is True   # valid ABA
    assert v.validate_routing_number("021000022") is False  # checksum broken
    assert v.validate_routing_number("12345678") is False   # wrong length


def test_npi_luhn_with_prefix() -> None:
    assert v.validate_npi("1234567893") is True   # valid NPI check digit
    assert v.validate_npi("1234567890") is False
    assert v.validate_npi("123456789") is False   # wrong length


@pytest.mark.parametrize("value", ["192.168.1.1", "::1", "2001:db8::1"])
def test_ip_valid(value: str) -> None:
    assert v.validate_ip_address(value) is True


@pytest.mark.parametrize("value", ["999.999.999.999", "abc", "", "12345"])
def test_ip_invalid(value: str) -> None:
    assert v.validate_ip_address(value) is False


def test_date_of_birth_range() -> None:
    assert v.validate_date_of_birth("1985-06-15") is True
    assert v.validate_date_of_birth("1899-01-01") is False  # before 1900
    assert v.validate_date_of_birth("2999-01-01") is False  # future
    assert v.validate_date_of_birth("not a date") is False
    assert v.validate_date_of_birth("") is False


def test_generic_date() -> None:
    assert v.validate_date("2026-01-31") is True
    assert v.validate_date("nonsense") is False


@pytest.mark.parametrize("code", ["E11.9", "I10", "J45.909", "Z99"])
def test_icd10_format(code: str) -> None:
    assert v.validate_icd10(code) is True


@pytest.mark.parametrize("code", ["U07.1", "123.4", "", "EEE11"])
def test_icd10_rejects_non_format(code: str) -> None:
    assert v.validate_icd10(code) is False


@pytest.mark.parametrize("code", ["99213", "0362T"])
def test_cpt_format(code: str) -> None:
    assert v.validate_cpt(code) is True


@pytest.mark.parametrize("code", ["9921", "ABCDE", ""])
def test_cpt_rejects_non_format(code: str) -> None:
    assert v.validate_cpt(code) is False


def test_geolocation_ranges() -> None:
    assert v.validate_geolocation("37.7749,-122.4194") is True
    assert v.validate_geolocation("91.0,0.0") is False    # lat out of range
    assert v.validate_geolocation("0.0,181.0") is False   # lon out of range
    assert v.validate_geolocation("37.7749") is False     # not a pair
    assert v.validate_geolocation("a,b") is False


def test_registry_lookup() -> None:
    assert v.get_validator("ssn") is v.validate_ssn
    assert v.get_validator(None) is None
    assert v.get_validator("does_not_exist") is None
