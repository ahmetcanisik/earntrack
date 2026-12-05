import csv
import sqlite3
from calendar import monthrange
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

DB_PATH = Path(__file__).resolve().parent / 'earnings.db'
console = Console()


def parse_amount(value):
    """Convert a positive USD amount to integer cents."""
    try:
        amount = Decimal(str(value).strip())
        if not amount.is_finite() or not 0 < amount <= Decimal('92233720368547758.07'):
            raise ValueError('Amount must be positive and within range.')
        cents = amount * 100
        if cents != cents.to_integral_value():
            raise ValueError('Use no more than two decimal places.')
        return int(cents)
    except (InvalidOperation, OverflowError):
        raise ValueError('Invalid amount.') from None


def parse_duration(value):
    """Validate a positive duration in whole minutes."""
    try:
        minutes = int(str(value).strip())
    except ValueError:
        raise ValueError('Duration must be a whole number.') from None
    if not 0 < minutes <= 2**63 - 1:
        raise ValueError('Duration must be positive and within range.')
    return minutes


def parse_date(value):
    """Validate an ISO calendar date."""
    value = str(value).strip()
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError
        return value
    except ValueError:
        raise ValueError('Use a valid date in YYYY-MM-DD format.') from None


def format_money(cents):
    return f'${Decimal(cents) / 100:,.2f}'


def format_duration(minutes):
    hours, remaining = divmod(minutes, 60)
    return f'{hours}h {remaining:02d}m'


def calculate_hourly_rate(total_cents, total_minutes):
    if total_cents < 0 or total_minutes < 0:
        raise ValueError('Values cannot be negative.')
    if total_minutes == 0:
        return Decimal('0.00')
    rate = Decimal(total_cents) * 60 / (100 * Decimal(total_minutes))
    return rate.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def init_db(db_path=DB_PATH):
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS earnings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT NOT NULL COLLATE NOCASE
                CHECK(length(trim(platform)) > 0),
            amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
            minutes INTEGER NOT NULL CHECK(minutes > 0),
            work_date TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT ''
        )''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_earnings_date '
                     'ON earnings(work_date)')


def validate_platform(value):
    value = str(value).strip()
    if not value:
        raise ValueError('Platform name cannot be empty.')
    return value


def validate_record(platform, amount, minutes, work_date, description=''):
    return (validate_platform(platform), parse_amount(amount),
            parse_duration(minutes), parse_date(work_date),
            str(description).strip())


def add_earning(platform, amount, minutes, work_date, description='',
                db_path=DB_PATH):
    record = validate_record(platform, amount, minutes, work_date, description)
    with closing(sqlite3.connect(db_path)) as conn, conn:
        cursor = conn.execute('''INSERT INTO earnings
            (platform, amount_cents, minutes, work_date, description)
            VALUES (?, ?, ?, ?, ?)''', record)
        return cursor.lastrowid


def get_earnings(db_path=DB_PATH):
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute('SELECT * FROM earnings '
                            'ORDER BY work_date DESC, id DESC').fetchall()


def get_earning(record_id, db_path=DB_PATH):
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute('SELECT * FROM earnings WHERE id = ?',
                            (record_id,)).fetchone()


def update_earning(record_id, platform, amount, minutes, work_date,
                   description='', db_path=DB_PATH):
    record = validate_record(platform, amount, minutes, work_date, description)
    with closing(sqlite3.connect(db_path)) as conn, conn:
        cursor = conn.execute('''UPDATE earnings SET platform = ?,
            amount_cents = ?, minutes = ?, work_date = ?, description = ?
            WHERE id = ?''', (*record, record_id))
        return cursor.rowcount > 0


def delete_earning(record_id, db_path=DB_PATH):
    with closing(sqlite3.connect(db_path)) as conn, conn:
        return conn.execute('DELETE FROM earnings WHERE id = ?',
                            (record_id,)).rowcount > 0


def calculate_totals(records):
    cents = sum(record['amount_cents'] for record in records)
    minutes = sum(record['minutes'] for record in records)
    return {'total_cents': cents, 'total_minutes': minutes,
            'hourly_rate': calculate_hourly_rate(cents, minutes),
            'count': len(records)}


def get_platform_stats(db_path=DB_PATH):
    groups = {}
    for record in get_earnings(db_path):
        groups.setdefault(record['platform'].casefold(), []).append(record)
    results = [dict(calculate_totals(records), platform=records[0]['platform'])
               for records in groups.values()]
    return sorted(results, key=lambda group: group['total_cents'], reverse=True)


def get_period_bounds(period, reference_date=None):
    reference = reference_date or date.today()
    if period == 'daily':
        start = end = reference
    elif period == 'weekly':
        start = reference - timedelta(days=reference.weekday())
        end = start + timedelta(days=min(6, (date.max - start).days))
    elif period == 'monthly':
        start = reference.replace(day=1)
        end = reference.replace(day=monthrange(reference.year, reference.month)[1])
    else:
        raise ValueError('Invalid statistics period.')
    return start.isoformat(), end.isoformat()


def get_period_stats(period, db_path=DB_PATH, reference_date=None):
    start, end = get_period_bounds(period, reference_date)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        records = conn.execute('SELECT * FROM earnings '
                               'WHERE work_date BETWEEN ? AND ?',
                               (start, end)).fetchall()
    return calculate_totals(records)


def export_csv(file_path, db_path=DB_PATH):
    records = get_earnings(db_path)
    destination = Path(file_path)
    if destination.suffix.lower() != '.csv':
        raise ValueError('Export filename must end with .csv.')
    if destination.resolve() == Path(db_path).resolve():
        raise ValueError('Cannot overwrite the database.')
    with destination.open('w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)
        writer.writerow(['id', 'platform', 'amount_usd', 'duration_minutes',
                         'date', 'description'])
        for record in records:
            writer.writerow([record['id'], record['platform'],
                             f"{Decimal(record['amount_cents']) / 100:.2f}",
                             record['minutes'], record['work_date'],
                             record['description']])
    return len(records)


def show_dashboard():
    stats = calculate_totals(get_earnings())
    table = Table(box=box.SIMPLE, show_header=False, expand=True)
    table.add_column('Metric', style='cyan')
    table.add_column('Value', justify='right', style='bold green')
    table.add_row('Total earnings', format_money(stats['total_cents']))
    table.add_row('Total work time', format_duration(stats['total_minutes']))
    table.add_row('Average hourly rate', f"${stats['hourly_rate']:,.2f}/h")
    table.add_row('Total records', str(stats['count']))
    console.print(Panel(table, title='[bold cyan]EarnTrack[/bold cyan]',
                        subtitle='Personal Earnings Tracker', border_style='cyan'))


def show_earnings():
    records = get_earnings()
    if not records:
        console.print('[yellow]No earnings recorded yet.[/yellow]')
        return
    table = Table(title='Earnings History', box=box.ROUNDED,
                  header_style='bold cyan')
    for column in ('ID', 'Platform', 'Amount', 'Duration', 'Date', 'Description'):
        table.add_column(column, overflow='fold')
    for record in records:
        table.add_row(str(record['id']), Text(record['platform']),
                      format_money(record['amount_cents']),
                      format_duration(record['minutes']), record['work_date'],
                      Text(record['description']))
    console.print(table)


def show_stats(title, label, groups):
    table = Table(title=title, box=box.ROUNDED, header_style='bold cyan')
    table.add_column(label)
    for column in ('Records', 'Earnings', 'Work Time', 'Hourly Rate'):
        table.add_column(column, justify='right')
    for name, stats in groups:
        table.add_row(Text(name), str(stats['count']),
                      format_money(stats['total_cents']),
                      format_duration(stats['total_minutes']),
                      f"${stats['hourly_rate']:,.2f}/h")
    console.print(table)


def show_platform_stats():
    stats = get_platform_stats()
    if not stats:
        console.print('[yellow]No platform statistics available.[/yellow]')
        return
    show_stats('Platform Statistics', 'Platform',
               [(group['platform'], group) for group in stats])


def show_period_stats():
    show_stats('Period Statistics', 'Period',
               [(period.capitalize(), get_period_stats(period))
                for period in ('daily', 'weekly', 'monthly')])
    console.print('[dim]Weekly statistics use Monday through Sunday.[/dim]')


def prompt_validated(message, validator, default=None):
    while True:
        value = Prompt.ask(message, default=default)
        try:
            validator(value)
            return value
        except ValueError as error:
            console.print(str(error), style='red', markup=False)


def prompt_record_id():
    return int(prompt_validated('Record ID', parse_duration))


def prompt_record(existing=None):
    platform = prompt_validated('Platform', validate_platform,
                                existing['platform'] if existing else None)
    amount = prompt_validated('Amount (USD)', parse_amount,
                              f"{Decimal(existing['amount_cents']) / 100:.2f}"
                              if existing else None)
    minutes = prompt_validated('Duration (minutes)', parse_duration,
                               str(existing['minutes']) if existing else None)
    work_date = prompt_validated('Date (YYYY-MM-DD)', parse_date,
                                 existing['work_date'] if existing
                                 else date.today().isoformat())
    description = Prompt.ask('Description', default=existing['description']
                             if existing else '')
    return platform, amount, minutes, work_date, '' if description == '-' else description


def handle_add():
    record_id = add_earning(*prompt_record())
    console.print(f'[green]Record #{record_id} added successfully.[/green]')


def handle_update():
    show_earnings()
    record_id = prompt_record_id()
    existing = get_earning(record_id)
    if existing is None:
        console.print('[red]Record not found.[/red]')
        return
    console.print('[dim]Press Enter to keep values. Enter - to clear the description.[/dim]')
    if update_earning(record_id, *prompt_record(existing)):
        console.print('[green]Record updated successfully.[/green]')
    else:
        console.print('[red]Record not found.[/red]')


def handle_delete():
    show_earnings()
    record_id = prompt_record_id()
    if get_earning(record_id) is None:
        console.print('[red]Record not found.[/red]')
        return
    if not Confirm.ask('Delete this record?', default=False):
        console.print('[yellow]Deletion cancelled.[/yellow]')
        return
    if delete_earning(record_id):
        console.print('[green]Record deleted successfully.[/green]')
    else:
        console.print('[red]Record not found.[/red]')


def handle_export():
    filename = Prompt.ask('Export filename',
                          default=f'earnings_{date.today().isoformat()}.csv')
    destination = Path(filename).expanduser()
    if destination.exists() and not Confirm.ask('Overwrite existing file?', default=False):
        console.print('[yellow]Export cancelled.[/yellow]')
        return
    count = export_csv(destination)
    console.print(f'[green]Exported {count} records.[/green]')
    console.print(str(destination.resolve()), markup=False)


def show_menu():
    menu = Table.grid(padding=(0, 2))
    menu.add_column(style='bold cyan')
    menu.add_column()
    options = ('Add earnings', 'List earnings', 'Edit earnings',
               'Delete earnings', 'Platform statistics', 'Period statistics',
               'Export to CSV')
    for number, label in enumerate(options, 1):
        menu.add_row(str(number), label)
    menu.add_row('0', 'Exit')
    console.print(Panel(menu, title='Main Menu', border_style='blue'))


def main():
    actions = {'1': handle_add, '2': show_earnings, '3': handle_update,
               '4': handle_delete, '5': show_platform_stats,
               '6': show_period_stats, '7': handle_export}
    try:
        init_db()
        while True:
            console.clear()
            show_dashboard()
            show_menu()
            choice = Prompt.ask('Select an option', choices=['0', *actions],
                                show_choices=False)
            if choice == '0':
                break
            try:
                actions[choice]()
            except (ValueError, sqlite3.Error, OSError) as error:
                console.print(str(error), style='red', markup=False)
            console.input('\n[dim]Press Enter to continue...[/dim]')
    except (KeyboardInterrupt, EOFError):
        console.print()
    except (sqlite3.Error, OSError) as error:
        console.print(str(error), style='red', markup=False)
    console.print('[cyan]Goodbye![/cyan]')


if __name__ == '__main__':
    main()
