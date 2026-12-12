FROM apache/superset:6.0.0
USER root
RUN uv pip install --python /app/.venv/bin/python psycopg2-binary==2.9.11
USER superset
ENV PYTHONPATH="/opt/dashboard:${PYTHONPATH}"
COPY superset/bootstrap.py superset/superset_config.py superset/schema.sql superset/transform.sql superset/dashboard_sidebar.py superset/dashboard_sidebar.js superset/dashboard_sidebar.css /opt/dashboard/
COPY data/locations.csv data/tashkent-weather-2025.csv data/global-weather-2025.csv /opt/weather-data/
