# weather_tool — CLI Weather Forecast Tool
A simple command-line tool that fetches a **10-day daily weather forecast** for any location on Earth and writes it to a JSON or CSV file.


## How to Run

```bash
python weather_tool.py --lat <LATITUDE> --lon <LONGITUDE> [OPTIONS]
```

### Arguments

| Argument | Required | Default | Description |
|---|---|---|---|
| `--lat` | ✅ | — | Latitude (-90 to 90) |
| `--lon` | ✅ | — | Longitude (-180 to 180) |
| `--format` | ❌ | `json` | Output format: `json` or `csv` |
| `--output` | ❌ | `forecast` | Output file path (extension auto-added) |

### Examples

```bash
# New York City — saves forecast.json
python weather_tool.py --lat 40.7128 --lon -74.0060

# Paris — CSV output
python weather_tool.py --lat 48.8566 --lon 2.3522 --format csv --output paris

# Sydney — explicit output path
python weather_tool.py --lat -33.8688 --lon 151.2093 --output /tmp/sydney --format json

# Help
python weather_tool.py --help
```

---

## Weather API

**[Open-Meteo](https://open-meteo.com/)** — free, open-source, no API key required.

- Endpoint: `https://api.open-meteo.com/v1/forecast`
- License: CC BY 4.0 (data from national weather services)
- No registration, no rate limits for reasonable use

### Why Open-Meteo?

It was the simplest choice that met all requirements: no credentials, reliable uptime, supports exactly 10-day forecasts, and returns clean JSON.

---

## Output Format

### JSON (default)

```json
{
  "generated_at": "2025-03-01T12:00:00+00:00",
  "forecast_days": 10,
  "location": {
    "latitude": 40.7,
    "longitude": -74.0,
    "timezone": "America/New_York",
    "timezone_abbreviation": "EST",
    "elevation_m": 51.0
  },
  "forecast": [
    {
      "date": "2025-03-01",
      "temp_max_c": 8.2,
      "temp_min_c": 1.4,
      "precipitation_mm": 0.0,
      "windspeed_max_kmh": 22.5,
      "weathercode": 2,
      "condition": "Partly cloudy"
    }
  ]
}
```

### CSV

```
date,temp_max_c,temp_min_c,precipitation_mm,windspeed_max_kmh,weathercode,condition
2025-03-01,8.2,1.4,0.0,22.5,2,Partly cloudy
```

---

## Error Handling

The tool exits with a descriptive message and a non-zero code on any failure:

| Exit Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Invalid user input (bad lat/lon, missing arguments) |
| `2` | Network or API error |
| `3` | File I/O error (e.g. permission denied) |


## Limitations & Tradeoffs

- **Temperature is Celsius only.** Adding a `--units` flag would be a natural extension.
- **Open-Meteo resolves coordinates to the nearest grid point** (typically ~1 km resolution), so the returned `latitude`/`longitude` in the output may differ slightly from your input.
- **No caching.** Each run makes a fresh API request. For repeated calls, a simple file-based cache would reduce latency.
- **Standard library only.** Using `requests` would make the HTTP code more concise, but avoids any install step.
