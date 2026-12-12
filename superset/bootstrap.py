"""Load the GitHub-sourced CSV snapshot and provision the Superset dashboard."""
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
from io import StringIO
from uuid import uuid5, NAMESPACE_URL

from sqlalchemy import create_engine, text
from superset.app import create_app


FILES = Path(__file__).resolve().parent
DATA_FILES = ("locations.csv", "tashkent-weather-2025.csv", "global-weather-2025.csv")
SCHEMA = "weather"
TABLE = "dashboard_weather_filtered"
SLUG = "tashkent-irrigation"
CITY = "Tashkent city reference"
GLOBAL = "Estimated global land average"
CHARTS = (
    ("Rainfall (mm)", "rainfall_mm", "SUM"),
    ("Reference ET₀ (mm)", "et0_mm", "SUM"),
    ("ET₀ − precipitation (mm)", "balance_mm", "SUM"),
    ("Mean air temperature (°C)", "temperature_c", "AVG"),
)


def read_dataset():
    revision = os.environ["DASHBOARD_GIT_REF"]
    github = f"https://github.com/azizxon23/FinalDashboard/blob/{revision}/data/"
    for filename in DATA_FILES:
        content = (Path("/opt/weather-data") / filename).read_bytes()
        records = list(csv.DictReader(StringIO(content.decode("utf-8"), newline="")))
        print(f"Loaded {len(records)} CSV records from {github}{filename}", flush=True)
        yield {"filename": filename, "url": github + filename,
               "sha": sha256(content).hexdigest(), "payload": json.dumps(records)}


def seed_weather(uri):
    sources = list(read_dataset())
    engine = create_engine(uri, hide_parameters=True)
    with engine.begin() as conn:
        conn.exec_driver_sql((FILES / "schema.sql").read_text())
        conn.execute(text("""
            INSERT INTO weather.source_file(filename, github_url, sha256, payload)
            VALUES (:filename, :url, :sha, CAST(:payload AS jsonb))
            ON CONFLICT (filename) DO UPDATE SET
                github_url = EXCLUDED.github_url, sha256 = EXCLUDED.sha256,
                payload = EXCLUDED.payload, loaded_at = now()
        """), sources)
        conn.exec_driver_sql((FILES / "transform.sql").read_text())
        reader = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'weather_reader'")).scalar()
        if reader is None:
            conn.execute(text("CREATE ROLE weather_reader LOGIN"))
        conn.execute(text("ALTER ROLE weather_reader PASSWORD :password"),
                     {"password": os.environ["WEATHER_READER_PASSWORD"]})
        conn.execute(text("GRANT USAGE ON SCHEMA weather TO weather_reader"))
        conn.execute(text("GRANT SELECT ON ALL TABLES IN SCHEMA weather TO weather_reader"))
        local = conn.execute(text("SELECT COUNT(*) FROM weather.observation")).scalar()
        global_count = conn.execute(text("SELECT COUNT(*) FROM weather.global_observation")).scalar()
        if (local, global_count) != (4745, 365):
            raise RuntimeError(f"Unexpected weather row counts: {local}, {global_count}")
    print(f"PostgreSQL transformed {local} local days and {global_count} global days.", flush=True)


def dataset(database, owner, name, columns, sql):
    table = db.session.query(SqlaTable).filter_by(database=database, schema=SCHEMA, table_name=name).first()
    if table is None:
        table = SqlaTable(table_name=name, schema=SCHEMA, database=database, owners=[owner],
                          main_dttm_col="day")
        db.session.add(table)
    table.sql = sql
    existing = {column.column_name for column in table.columns}
    table.columns.extend(
        TableColumn(column_name=column, type=kind, is_dttm=column in ("day", "bucket"), filterable=True, groupby=True)
        for column, kind in columns.items() if column not in existing
    )
    db.session.flush()
    return table


def store_chart(title, key, table, owner, form):
    chart_uuid = uuid5(NAMESPACE_URL, SLUG + "/" + key)
    chart = db.session.query(Slice).filter_by(uuid=chart_uuid).first()
    form = {"datasource": f"{table.id}__table", "time_range": "No filter", **form}
    if chart is None:
        chart = Slice(uuid=chart_uuid, owners=[owner])
        db.session.add(chart)
    chart.slice_name = title
    chart.viz_type = form["viz_type"]
    chart.datasource_type = "table"
    chart.datasource_id = table.id
    chart.datasource_name = table.table_name
    chart.params = json.dumps(form)
    chart.query_context = None
    return chart


def sql_metric(column, aggregate, label):
    return {"expressionType": "SQL", "sqlExpression": f"{aggregate}({column})",
            "label": label, "optionName": column, "hasCustomLabel": True}


# Superset forwards dashboard URL inputs to the virtual datasets. Values are
# validated before interpolation, and where_in quotes the location as a SQL literal.
LOCATION = "{{ [url_param('weather_location', 'Tashkent city reference', escape_result=False)] | where_in }}"
GRAIN = "{{ dashboard_grain(url_param('weather_grain', 'month')) }}"
START = "{{ dashboard_date(url_param('weather_from', '2025-01-01'), '2025-01-01') }}"
END = "{{ dashboard_date(url_param('weather_until', '2026-01-01'), '2026-01-01') }}"
WATER = "{{ dashboard_amount(url_param('weather_water', '10'), '10', 1000000) }}"
AREA = "{{ dashboard_amount(url_param('weather_area', '1'), '1', 1000000) }}"

def weather_sql(view, bucket=False):
    extra = f", date_trunc('{GRAIN}', day) AS bucket" if bucket else ""
    return f"""SELECT *{extra} FROM weather.{view}
               WHERE location IN {LOCATION}
                 AND day >= DATE '{START}' AND day < DATE '{END}'"""


def prediction_sql():
    return f"""
        SELECT o.day::timestamp AS day, date_trunc('{GRAIN}', o.day::timestamp) AS bucket,
               l.name AS location, s.label AS scenario, {WATER}::numeric AS water_litres,
               {AREA}::numeric AS area_m2, p.estimated_days, p.depletion_date, p.status,
               to_char(o.day, 'MM') AS month
        FROM weather.observation o JOIN weather.location l USING (location_id)
        JOIN weather.location_scenario ls USING (location_id)
        JOIN weather.crop_scenario s USING (scenario_id)
        CROSS JOIN LATERAL weather.predict_water_duration(
            o.location_id, o.day, {WATER}, {AREA}, s.scenario_id, 30
        ) p
        WHERE l.name IN {LOCATION} AND o.day >= DATE '{START}' AND o.day < DATE '{END}'
    """


def make_chart(title, column, aggregate, table, owner):
    metric = sql_metric(column, aggregate, title)
    form = {
        "datasource": f"{table.id}__table", "viz_type": "echarts_timeseries_bar" if column == "rainfall_mm" else "echarts_timeseries_line",
        "x_axis": "bucket", "time_grain_sqla": "P1D", "time_range": "No filter",
        "metrics": [metric], "groupby": ["series"], "row_limit": 10000,
        "order_desc": False, "show_legend": True, "legendType": "scroll",
        "legendOrientation": "top", "truncateYAxis": True,
        "y_axis_format": ",.1f", "tooltipTimeFormat": "smart_date",
    }
    return store_chart(title, column, table, owner, form)



def dashboard_layout(charts):
    result = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
        "GRID_ID": {"id": "GRID_ID", "type": "GRID", "children": [], "parents": ["ROOT_ID"]},
    }
    result["GRID_ID"]["children"].append("ROW-controls")
    result["ROW-controls"] = {"id": "ROW-controls", "type": "ROW", "children": ["MARKDOWN-controls"],
                              "parents": ["ROOT_ID", "GRID_ID"], "meta": {"background": "BACKGROUND_TRANSPARENT"}}
    result["MARKDOWN-controls"] = {
        "id": "MARKDOWN-controls", "type": "MARKDOWN", "children": [],
        "parents": ["ROOT_ID", "GRID_ID", "ROW-controls"],
        "meta": {"width": 12, "height": 10, "code": "[Choose dates, grouping, water, and plot area](/weather-dashboard/)"},
    }
    for index in range((len(charts) + 1) // 2):
        row_id = f"ROW-{index}"
        result["GRID_ID"]["children"].append(row_id)
        parents = ["ROOT_ID", "GRID_ID"]
        keys = []
        for chart in charts[index * 2:index * 2 + 2]:
            key = f"CHART-{chart.id}"
            keys.append(key)
            result[key] = {"id": key, "type": "CHART", "children": [], "parents": [*parents, row_id],
                           "meta": {"chartId": chart.id, "uuid": str(chart.uuid),
                                    "sliceName": chart.slice_name, "width": 12 if index == len(charts) // 2 and len(charts) % 2 else 6, "height": 46}}
        result[row_id] = {"id": row_id, "type": "ROW", "children": keys, "parents": parents,
                          "meta": {"background": "BACKGROUND_TRANSPARENT"}}
    return result


def filter_config(key, name, kind, targets, mask, control=None):
    return {
        "id": f"NATIVE_FILTER-{key}", "name": name, "filterType": kind, "type": "NATIVE_FILTER",
        "targets": targets, "defaultDataMask": mask, "controlValues": control or {},
        "cascadeParentIds": [], "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
        "description": "",
    }


def seed_dashboard(app, uri):
    manager = app.appbuilder.sm
    owner = manager.find_user(username="admin")
    if owner is None:
        owner = manager.add_user("admin", "Dashboard", "Admin", "admin@localhost.invalid",
                                 manager.find_role("Admin"), os.environ["DASHBOARD_ADMIN_PASSWORD"])
    dashboard = db.session.query(Dashboard).filter_by(slug=SLUG).first()
    database = db.session.query(Database).filter_by(database_name="Tashkent ERA5 weather").first()
    if database is None:
        database = Database(database_name="Tashkent ERA5 weather", expose_in_sqllab=True)
        database.set_sqlalchemy_uri(uri)
        db.session.add(database)
        db.session.flush()
    common = {"day": "TIMESTAMP", "location": "TEXT", "month": "TEXT"}
    table = dataset(database, owner, TABLE, {
        **common, "bucket": "TIMESTAMP", "series": "TEXT",
        **{key: "NUMERIC" for _, key, _ in CHARTS},
    }, weather_sql("dashboard_weather", bucket=True))
    pie = dataset(database, owner, "precipitation_mix_filtered", {
        **common, "component": "TEXT", "amount_mm": "NUMERIC",
    }, weather_sql("precipitation_mix"))
    predictions = dataset(database, owner, "prediction_scenarios_filtered", {
        **common, "bucket": "TIMESTAMP", "scenario": "TEXT",
        "water_litres": "NUMERIC", "area_m2": "NUMERIC", "estimated_days": "NUMERIC",
        "depletion_date": "DATE", "status": "TEXT",
    }, prediction_sql())
    charts = [make_chart(*spec, table, owner) for spec in CHARTS]
    charts.append(store_chart("Precipitation composition (water equivalent)", "precipitation_mix", pie, owner, {
        "viz_type": "pie", "groupby": ["component"], "metric": sql_metric("amount_mm", "SUM", "Precipitation (mm)"),
        "row_limit": 10, "show_legend": True, "show_labels": True, "label_type": "key_percent",
    }))
    charts.append(store_chart("Prediction · estimated water duration (days)", "prediction_line", predictions, owner, {
        "viz_type": "echarts_timeseries_line", "x_axis": "bucket", "time_grain_sqla": "P1D",
        "metrics": [sql_metric("estimated_days", "AVG", "Estimated days")],
        "groupby": ["scenario"], "row_limit": 12000, "show_legend": True, "y_axis_format": ",.2f",
    }))
    charts.append(store_chart("Prediction details · historical start dates", "prediction_table", predictions, owner, {
        "viz_type": "table", "query_mode": "raw", "row_limit": 12000, "page_length": 10,
        "all_columns": ["day", "location", "scenario", "water_litres", "area_m2",
                        "estimated_days", "depletion_date", "status"],
        "order_by_cols": [json.dumps(["day", True])], "include_search": True,
        "granularity_sqla": "day",
    }))
    db.session.flush()
    def option_filter(key, label, targets, included_charts, default=None, multi=False):
        default_mask = {}
        if default is not None:
            default_mask = {"extraFormData": {"filters": [{"col": key, "op": "IN", "val": [default]}]},
                            "filterState": {"value": [default], "label": str(default)}}
        item = filter_config(key, label, "filter_select",
                             [{"datasetId": ds.id, "column": {"name": key}} for ds in targets],
                             default_mask, {"multiSelect": multi, "enableEmptyFilter": False,
                                            "defaultToFirstItem": False})
        item["scope"]["excluded"] = [chart.id for chart in charts if chart not in included_charts]
        return item

    filters = [
        option_filter("month", "Calendar month", [table, pie, predictions], charts, multi=True),
        option_filter("series", "Weather comparison", [table], charts[:4], multi=True),
        option_filter("scenario", "Crop demand scenario", [predictions], charts[-2:], multi=True),
    ]
    if dashboard is None:
        dashboard = Dashboard(dashboard_title="Tashkent Irrigation Observatory", slug=SLUG,
                              owners=[owner], published=True)
        db.session.add(dashboard)
    version = "weather-period-controls-v3"
    metadata = json.loads(dashboard.json_metadata or "{}")
    if metadata.get("weather_dashboard_version") != version:
        dashboard.slices = charts
        dashboard.position_json = json.dumps(dashboard_layout(charts))
        dashboard.json_metadata = json.dumps({
            **metadata, "weather_dashboard_version": version,
            "native_filter_configuration": filters,
        })
    db.session.commit()
    print(f"Created dashboard with {len(charts)} charts at /superset/dashboard/{SLUG}/", flush=True)


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        from superset.connectors.sqla.models import SqlaTable, TableColumn
        from superset.extensions import db
        from superset.models.core import Database
        from superset.models.dashboard import Dashboard
        from superset.models.slice import Slice

        uri = app.config["SQLALCHEMY_DATABASE_URI"]
        seed_weather(uri)
        seed_dashboard(app, uri)
