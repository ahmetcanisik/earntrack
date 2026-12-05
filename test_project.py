import csv
from datetime import date
from decimal import Decimal

import pytest

from project import (
    add_earning, calculate_hourly_rate, calculate_totals, delete_earning,
    export_csv, format_duration, format_money, get_earning, get_earnings,
    get_period_bounds, get_period_stats, get_platform_stats, init_db,
    parse_amount, parse_date, parse_duration, update_earning, validate_record,
)


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / 'test_earnings.db'
    init_db(path)
    return path


@pytest.mark.parametrize('value, expected', [
    ('10', 1000), ('10.50', 1050), ('0.01', 1), ('0.10', 10),
    ('99.99', 9999), (' 12.50 ', 1250), (Decimal('15.25'), 1525),
])
def test_parse_amount(value, expected):
    assert parse_amount(value) == expected


@pytest.mark.parametrize('value', ['', 'abc', '0', '-10', '10.999', 'NaN',
                                   'Infinity', '-Infinity', '1,50', '1e30'])
def test_parse_amount_invalid(value):
    with pytest.raises(ValueError):
        parse_amount(value)


@pytest.mark.parametrize('value, expected', [('1', 1), ('60', 60),
                                             (90, 90), (' 45 ', 45)])
def test_parse_duration(value, expected):
    assert parse_duration(value) == expected


@pytest.mark.parametrize('value', ['0', '-1', '1.5', 'abc', '', '60.0', 2**63])
def test_parse_duration_invalid(value):
    with pytest.raises(ValueError):
        parse_duration(value)


@pytest.mark.parametrize('value', ['2026-12-01', '2024-02-29', '2026-12-31'])
def test_parse_date(value):
    assert parse_date(value) == value


@pytest.mark.parametrize('value', ['2026-02-29', '2026-13-01', '2026-04-31',
                                   '01-12-2026', '2026-1-1', '20261201', ''])
def test_parse_date_invalid(value):
    with pytest.raises(ValueError):
        parse_date(value)


@pytest.mark.parametrize('cents, minutes, expected', [
    (900, 60, '9.00'), (1800, 120, '9.00'), (450, 30, '9.00'),
    (1000, 180, '3.33'), (100, 160, '0.38'), (0, 60, '0.00'),
    (1000, 0, '0.00'), (0, 0, '0.00'),
])
def test_calculate_hourly_rate(cents, minutes, expected):
    assert calculate_hourly_rate(cents, minutes) == Decimal(expected)


@pytest.mark.parametrize('cents, minutes', [(-100, 60), (100, -60)])
def test_calculate_hourly_rate_invalid(cents, minutes):
    with pytest.raises(ValueError):
        calculate_hourly_rate(cents, minutes)


def test_format_money():
    assert format_money(123456) == '$1,234.56'
    assert format_money(0) == '$0.00'


def test_format_duration():
    assert format_duration(125) == '2h 05m'
    assert format_duration(0) == '0h 00m'


def test_validate_record():
    assert validate_record(' Outlier ', '9.50', '60', '2026-12-01', ' AI ') == (
        'Outlier', 950, 60, '2026-12-01', 'AI')
    with pytest.raises(ValueError):
        validate_record(' ', '10', 60, '2026-12-01')


def test_init_db(db_path):
    assert db_path.exists()
    init_db(db_path)
    assert get_earnings(db_path) == []


def test_add_earning(db_path):
    key = add_earning('Outlier', '9.50', 60, '2026-12-01', 'AI', db_path)
    row = get_earning(key, db_path)
    assert tuple(row) == (key, 'Outlier', 950, 60, '2026-12-01', 'AI')
    assert isinstance(row['amount_cents'], int)
    init_db(db_path)
    assert get_earning(key, db_path)['amount_cents'] == 950


def test_add_earning_invalid(db_path):
    with pytest.raises(ValueError):
        add_earning('Outlier', '-10', 60, '2026-12-01', db_path=db_path)
    assert get_earnings(db_path) == []


def test_add_earning_sql_injection(db_path):
    name = "Outlier'); DROP TABLE earnings; --"
    key = add_earning(name, '10', 60, '2026-12-01', db_path=db_path)
    assert get_earning(key, db_path)['platform'] == name
    assert len(get_earnings(db_path)) == 1


def test_get_earnings(db_path):
    for day in (1, 3, 2):
        add_earning('Appen', '5', 60, f'2026-12-0{day}', db_path=db_path)
    assert [r['work_date'] for r in get_earnings(db_path)] == [
        '2026-12-03', '2026-12-02', '2026-12-01']
    assert get_earning(999, db_path) is None


def test_update_earning(db_path):
    key = add_earning('Outlier', '9', 60, '2026-12-01', db_path=db_path)
    assert update_earning(key, 'Appen', '12.50', 90, '2026-12-02', 'New', db_path)
    assert tuple(get_earning(key, db_path)) == (
        key, 'Appen', 1250, 90, '2026-12-02', 'New')
    assert not update_earning(999, 'Appen', '10', 60, '2026-12-01', db_path=db_path)
    with pytest.raises(ValueError):
        update_earning(key, 'Appen', '-10', 60, '2026-12-01', db_path=db_path)
    assert get_earning(key, db_path)['amount_cents'] == 1250


def test_delete_earning(db_path):
    key = add_earning('Appen', '2.50', 30, '2026-12-01', db_path=db_path)
    assert delete_earning(key, db_path)
    assert get_earning(key, db_path) is None
    assert not delete_earning(key, db_path)


def test_calculate_totals():
    records = [{'amount_cents': 900, 'minutes': 60},
               {'amount_cents': 600, 'minutes': 60},
               {'amount_cents': 300, 'minutes': 30}]
    assert calculate_totals(records) == dict(total_cents=1800, total_minutes=150,
                                           hourly_rate=Decimal('7.20'), count=3)
    assert calculate_totals([]) == dict(total_cents=0, total_minutes=0,
                                      hourly_rate=Decimal('0.00'), count=0)


def test_get_platform_stats(db_path):
    assert get_platform_stats(db_path) == []
    for name, amount, minutes in [('Outlier', '9', 60), ('outlier', '18', 120),
                                  ('Appen', '6', 60)]:
        add_earning(name, amount, minutes, '2026-12-01', db_path=db_path)
    stats = get_platform_stats(db_path)
    assert len(stats) == 2
    assert stats[0]['platform'].casefold() == 'outlier'
    assert stats[0]['total_cents'] == 2700
    assert stats[0]['hourly_rate'] == Decimal('9.00')
    assert stats[1]['total_cents'] == 600


@pytest.mark.parametrize('period, reference, expected', [
    ('daily', date(2026, 12, 1), ('2026-12-01', '2026-12-01')),
    ('weekly', date(2026, 12, 1), ('2026-11-30', '2026-12-06')),
    ('monthly', date(2026, 12, 1), ('2026-12-01', '2026-12-31')),
    ('monthly', date(2024, 2, 15), ('2024-02-01', '2024-02-29')),
    ('monthly', date(9999, 12, 15), ('9999-12-01', '9999-12-31')),
    ('weekly', date(2027, 1, 1), ('2026-12-28', '2027-01-03')),
])
def test_get_period_bounds(period, reference, expected):
    assert get_period_bounds(period, reference) == expected


@pytest.mark.parametrize('period, cents, minutes, count', [
    ('daily', 900, 60, 1), ('weekly', 2100, 180, 3), ('monthly', 2400, 210, 3),
])
def test_get_period_stats(db_path, period, cents, minutes, count):
    for row in [('Outlier', '9', 60, '2026-12-01'),
                ('Appen', '6', 60, '2026-11-30'),
                ('Appen', '6', 60, '2026-12-02'),
                ('Outlier', '9', 90, '2026-12-15'),
                ('Clickworker', '5', 60, '2026-11-20')]:
        add_earning(*row, db_path=db_path)
    stats = get_period_stats(period, db_path, date(2026, 12, 1))
    assert (stats['total_cents'], stats['total_minutes'], stats['count']) == (
        cents, minutes, count)


def test_export_csv(db_path, tmp_path):
    destination = tmp_path / 'export.csv'
    assert export_csv(destination, db_path) == 0
    add_earning('Outlier', '9.50', 60, '2026-12-01', 'AI, review', db_path)
    assert export_csv(destination, db_path) == 1
    with destination.open(newline='', encoding='utf-8') as file:
        rows = list(csv.DictReader(file))
    assert rows[0]['amount_usd'] == '9.50'
    assert rows[0]['description'] == 'AI, review'
    with pytest.raises(ValueError):
        export_csv(tmp_path / 'export.txt', db_path)
