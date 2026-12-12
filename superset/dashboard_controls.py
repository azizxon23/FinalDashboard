"""Presentation controls for the local Superset dashboard."""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode

from flask import render_template_string, request
from flask_login import login_required
from sqlalchemy import text

FIRST_DAY = date(2025, 1, 1)
LAST_DAY = date(2025, 12, 31)
GRAINS = {"day": "Daily", "week": "Weekly", "month": "Monthly"}
DEFAULT_LOCATION = "Tashkent city reference"


def dashboard_date(value, default):
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        return default
    return parsed.isoformat() if FIRST_DAY <= parsed <= LAST_DAY + timedelta(days=1) else default


def dashboard_amount(value, default, maximum):
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return default
    if not number.is_finite() or not Decimal("0.01") <= number <= Decimal(str(maximum)):
        return default
    return format(number.quantize(Decimal("0.01")), "f")


def dashboard_grain(value):
    return value if value in GRAINS else "month"


def register(app):
    from superset.extensions import db

    @app.get("/weather-dashboard/")
    @login_required
    def weather_dashboard():
        locations = list(db.session.execute(text("SELECT name FROM weather.location ORDER BY name")).scalars())
        args = request.args
        values = {
            "from": args.get("from", "01.01.2025"), "through": args.get("through", "31.12.2025"),
            "grain": args.get("grain", "month"), "location": args.get("location", DEFAULT_LOCATION),
            "water": args.get("water", "10"), "area": args.get("area", "1"),
        }
        error = ""
        try:
            start, end = (datetime.strptime(values[key], "%d.%m.%Y").date() for key in ("from", "through"))
            if not FIRST_DAY <= start <= end <= LAST_DAY:
                raise ValueError("Choose dates in order between 01.01.2025 and 31.12.2025.")
            if (start.strftime("%d.%m.%Y"), end.strftime("%d.%m.%Y")) != (values["from"], values["through"]):
                raise ValueError("Enter both dates in DD.MM.YYYY format.")
            if values["location"] not in locations or values["grain"] not in GRAINS:
                raise ValueError("Choose a location and a grouping from the lists.")
            water = dashboard_amount(values["water"], None, 1000000)
            area = dashboard_amount(values["area"], None, 1000000)
            if water is None or area is None:
                raise ValueError("Enter water and area between 0.01 and 1,000,000.")
        except ValueError as exc:
            error = str(exc) if str(exc).startswith(("Choose", "Enter")) else "Enter valid dates in DD.MM.YYYY format."
        dashboard = None
        if not error:
            query = urlencode({"standalone": 2, "weather_from": start.isoformat(),
                               "weather_until": (end + timedelta(days=1)).isoformat(),
                               "weather_grain": values["grain"], "weather_location": values["location"],
                               "weather_water": water, "weather_area": area})
            dashboard = "/superset/dashboard/tashkent-irrigation/?" + query
        page = Path(__file__).with_name("dashboard_controls.html").read_text()
        return render_template_string(page, values=values, locations=locations, grains=GRAINS,
                                      dashboard=dashboard, error=error)
