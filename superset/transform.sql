INSERT INTO weather.location(location_id, name)
SELECT item.location_id, item.name
FROM weather.source_file f
CROSS JOIN LATERAL jsonb_to_recordset(f.payload) AS item(location_id text, name text)
WHERE f.filename = 'locations.csv'
ON CONFLICT (location_id) DO UPDATE SET name = EXCLUDED.name;

INSERT INTO weather.location_profile
SELECT item.*
FROM weather.source_file f
CROSS JOIN LATERAL jsonb_to_recordset(f.payload) AS item(
    location_id text, sample_latitude double precision, sample_longitude double precision,
    grid_latitude double precision, grid_longitude double precision
)
WHERE f.filename = 'locations.csv'
ON CONFLICT (location_id) DO UPDATE SET
    sample_latitude = EXCLUDED.sample_latitude, sample_longitude = EXCLUDED.sample_longitude,
    grid_latitude = EXCLUDED.grid_latitude, grid_longitude = EXCLUDED.grid_longitude;

INSERT INTO weather.observation
SELECT item.*
FROM weather.source_file f
CROSS JOIN LATERAL jsonb_to_recordset(f.payload) AS item(
    location_id text, day date, rainfall_mm numeric, precipitation_mm numeric,
    et0_mm numeric, temperature_c numeric, humidity_pct numeric, wind_kmh numeric
)
WHERE f.filename = 'tashkent-weather-2025.csv'
ON CONFLICT (location_id, day) DO UPDATE SET
    rainfall_mm = EXCLUDED.rainfall_mm, precipitation_mm = EXCLUDED.precipitation_mm,
    et0_mm = EXCLUDED.et0_mm, temperature_c = EXCLUDED.temperature_c,
    humidity_pct = EXCLUDED.humidity_pct, wind_kmh = EXCLUDED.wind_kmh;

INSERT INTO weather.global_observation
SELECT item.*
FROM weather.source_file f
CROSS JOIN LATERAL jsonb_to_recordset(f.payload) AS item(
    day date, rainfall_mm numeric, precipitation_mm numeric, et0_mm numeric, temperature_c numeric
)
WHERE f.filename = 'global-weather-2025.csv'
ON CONFLICT (day) DO UPDATE SET
    rainfall_mm = EXCLUDED.rainfall_mm, precipitation_mm = EXCLUDED.precipitation_mm,
    et0_mm = EXCLUDED.et0_mm, temperature_c = EXCLUDED.temperature_c;

INSERT INTO weather.crop_scenario VALUES
('low', 'Low Kc (0.70)', 0.70), ('reference', 'Reference Kc (1.00)', 1.00), ('high', 'High Kc (1.15)', 1.15)
ON CONFLICT (scenario_id) DO UPDATE SET label = EXCLUDED.label, kc = EXCLUDED.kc;

INSERT INTO weather.location_scenario
SELECT location_id, scenario_id FROM weather.location CROSS JOIN weather.crop_scenario
ON CONFLICT DO NOTHING;
