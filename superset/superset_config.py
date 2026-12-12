import os

from dashboard_sidebar import dashboard_amount, dashboard_date, dashboard_grain, register

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
SQLALCHEMY_DATABASE_URI = (
    "postgresql+psycopg2://superset:" + os.environ["POSTGRES_PASSWORD"] + "@db:5432/superset"
)
SCARF_ANALYTICS = False

FEATURE_FLAGS = {"ENABLE_TEMPLATE_PROCESSING": True}
FLASK_APP_MUTATOR = register
JINJA_CONTEXT_ADDONS = {
    "dashboard_amount": dashboard_amount,
    "dashboard_date": dashboard_date,
    "dashboard_grain": dashboard_grain,
}
