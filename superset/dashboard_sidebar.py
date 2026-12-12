"""Add presentation controls to this project's native Superset dashboard."""
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import request, send_from_directory

FIRST_DAY = date(2025, 1, 1)
END_EXCLUSIVE = date(2026, 1, 1)
FILES = Path(__file__).resolve().parent


def dashboard_date(value, default):
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        return default
    return parsed.isoformat() if FIRST_DAY <= parsed <= END_EXCLUSIVE else default


def dashboard_amount(value, default, maximum):
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return default
    if not number.is_finite() or not Decimal("0.01") <= number <= Decimal(str(maximum)):
        return default
    return format(number.quantize(Decimal("0.01")), "f")


def dashboard_grain(value):
    return value if value in ("day", "week", "month") else "month"


def register(app):
    @app.get("/weather-sidebar.js")
    def weather_sidebar_script():
        return send_from_directory(FILES, "dashboard_sidebar.js")

    @app.get("/weather-sidebar.css")
    def weather_sidebar_styles():
        return send_from_directory(FILES, "dashboard_sidebar.css")

    @app.after_request
    def add_weather_sidebar(response):
        if (request.path.rstrip("/") == "/superset/dashboard/tashkent-irrigation"
                and response.status_code == 200 and response.mimetype == "text/html"):
            html = response.get_data(as_text=True)
            html = html.replace("</head>", '<link rel="stylesheet" href="/weather-sidebar.css"></head>', 1)
            response.set_data(html.replace("</body>", '<script src="/weather-sidebar.js" defer></script></body>', 1))
        return response
