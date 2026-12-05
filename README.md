# EarnTrack

#### Video Demo: <video src="https://github.com/ahmetcanisik/earntrack/raw/refs/heads/main/EarnTrack.mp4" width="640" height="360" controls></video>

## Description

EarnTrack is a terminal-based application for tracking freelance earnings and working hours. I designed this project to manage earnings from platforms such as Outlier, Appen, and Clickworker without having to maintain separate spreadsheets.

The application allows users to record their earnings, track how much time they spend working, and compare their hourly earnings across different platforms. All records are stored locally in an SQLite database, so the data remains available between sessions.

The main purpose of EarnTrack is to make it easier to understand how much money freelance work generates and whether the time spent on each platform is worthwhile.

## Features

- Add, list, edit, and delete earnings records.
- Record platform names, USD amounts, working time, dates, and descriptions.
- View total earnings and total working time.
- Calculate average hourly earnings.
- Compare earnings and hourly rates across platforms.
- View daily, weekly, and monthly statistics.
- Export earnings records to a CSV file.
- Store data locally using SQLite.
- Display information through a terminal interface built with Rich.
- Validate user input and handle common errors.

## Installation

Python 3.10 or later is recommended. Install the required dependencies:

```bash
python -m pip install -r requirements.txt
```

SQLite, Decimal, CSV, and Datetime are part of the Python standard library and do not require separate installation.

## Usage

Start the application:

```bash
python project.py
```

The main screen displays total earnings, total working time, average hourly earnings, and the number of saved records.

Select an option from the menu to manage records or view statistics.

When adding a record, enter the platform name, earnings in USD, working time in minutes, and the date. A description can also be included. Dates use the YYYY-MM-DD format.

Existing records can be edited or deleted using their unique IDs. When editing a record, pressing Enter keeps the current value. Entering a hyphen clears the description.

Weekly statistics cover Monday through Sunday. Monthly statistics cover the current calendar month.

The CSV export option saves all earnings records to a file that can be opened with spreadsheet applications.

## File Structure

- `project.py`: Application logic, database operations, calculations, input validation, and terminal interface.
- `test_project.py`: Automated tests for the application.
- `requirements.txt`: External Python dependencies.
- `README.md`: Project documentation.
- `earnings.db`: SQLite database created automatically when the application starts.

## Design Choices

I chose SQLite because this is a personal desktop application that does not need a separate database server. It provides persistent storage while keeping installation and configuration simple.

Monetary values are stored as integer cents rather than floating-point numbers. Decimal is used when processing amounts and calculating hourly earnings to avoid common floating-point precision problems.

Working time is stored in whole minutes. The hourly rate is calculated by dividing total earnings by total working hours rather than averaging individual hourly rates.

Rich provides readable tables, colored messages, and a simple menu without requiring a graphical interface.

Database operations and calculations are separated from the terminal interface into individual functions. This makes the application easier to maintain and test.

## Testing

The project uses pytest for automated testing.

```bash
python -m pytest -v
```

The tests cover input validation, monetary calculations, database operations, platform statistics, date ranges, and CSV exports.

Temporary SQLite databases are created during testing to ensure that the user's actual earnings records are not modified.
