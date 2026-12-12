"""Convert the reproducible ERA5 snapshots to the CSV inputs used by Docker."""
import csv
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
METRICS = {
    "rainfall_mm": "rain_sum",
    "precipitation_mm": "precipitation_sum",
    "et0_mm": "et0_fao_evapotranspiration",
    "temperature_c": "temperature_2m_mean",
    "humidity_pct": "relative_humidity_2m_mean",
    "wind_kmh": "wind_speed_10m_mean",
}


def load(name):
    return json.loads((DATA / name).read_text())


def export(name, columns, rows):
    with (DATA / name).open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def main():
    points = load("locations.json")
    weather = load("weather-2025.json")
    export("locations.csv",
           ["location_id", "name", "sample_latitude", "sample_longitude", "grid_latitude", "grid_longitude"],
           ([p["id"], p["name"], p["lat"], p["lon"], weather[p["id"]]["latitude"], weather[p["id"]]["longitude"]]
            for p in points))
    export("tashkent-weather-2025.csv", ["location_id", "day", *METRICS],
           ([point["id"], day, *(daily[key][i] for key in METRICS.values())]
            for point in points for daily in [weather[point["id"]]["daily"]]
            for i, day in enumerate(daily["time"])))
    global_metrics = list(METRICS.values())[:4]
    export("global-weather-2025.csv", ["day", *list(METRICS)[:4]],
           ([row["date"], *(row[key] for key in global_metrics)] for row in load("global-2025.json")))


if __name__ == "__main__":
    main()
