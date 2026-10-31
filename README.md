# UCU Table

UCU Table is a small internal food-service operations demo for a campus
cafeteria or restaurant. It helps staff take orders, move them through the
kitchen and delivery workflow, record payment, issue a receipt, and review
sales and stock information.

## What is included

- Cashier and manager roles
- Pickup and delivery orders
- Cash and simulated mobile-money payments
- Kitchen board and rider assignment
- VAT-inclusive receipts, sales dashboard and stock alerts
- Flask web interface that works on desktop and phone
- Automated tests

## Requirements on another PC

- Windows 10 or 11
- Python 3.10 or later, installed from [python.org](https://www.python.org/downloads/)
- Internet connection for the first `pip install`

No database file is needed. UCU Table creates a fresh local SQLite database
when it starts.

## Run it

1. Download or clone this repository.
2. Open the folder in File Explorer.
3. Double-click `run.bat`.
4. It stops any earlier UCU Table copy using port 5050, then prints the folder
   and Git version it is starting. This prevents an older local copy appearing
   in the browser by mistake.
5. Open `http://127.0.0.1:5050` in a browser. Leave the launcher window open
   while using the app; press `Ctrl + C` there when finished.

If Windows asks which app should run the file, choose Python.

## Run it from PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python webapp.py
```

## Run the tests

```powershell
python -m unittest discover -v
```

## Project layout

```text
app/        Business rules, data models, payment simulation and SQLite access
web/        Flask routes, templates, styles, scripts and UCU Table logo
database/   Database schema used to create a fresh local database
tests/      Automated checks for key business rules and web pages
docs/       Proposal, report template and presentation slides
webapp.py   Application entry point
```

## Project documents

Open [`docs/README.md`](docs/README.md) for the proposal, report template,
client summary and detailed presentation slides.

## Important note

This is a demonstration system. Payments and fiscal references are simulated.
Before real business use, replace the sample staff accounts, business details,
payment integration and tax configuration with approved production values.
