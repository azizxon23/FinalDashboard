"""Add presentation controls to this project's native Superset dashboard."""
from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path

from flask import request, send_from_directory
from markupsafe import escape

FIRST_DAY = date(2025, 1, 1)
END_EXCLUSIVE = date(2026, 1, 1)
FILES = Path(__file__).resolve().parent
SCRIPT_VERSION = sha256((FILES / "dashboard_sidebar.js").read_bytes()).hexdigest()[:12]
STYLE_VERSION = sha256((FILES / "dashboard_sidebar.css").read_bytes()).hexdigest()[:12]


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
            style = f'<link rel="stylesheet" href="/weather-sidebar.css?v={STYLE_VERSION}">'
            html = html.replace("</head>", style + "</head>", 1)
            nonce = escape(getattr(request, "csp_nonce", ""))
            script = f'<script nonce="{nonce}" src="/weather-sidebar.js?v={SCRIPT_VERSION}" defer></script>'
            response.set_data(html.replace("</body>", script + "</body>", 1))
        return response
