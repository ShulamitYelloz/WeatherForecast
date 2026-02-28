import argparse
import sys
from pathlib import Path
import csv
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from io import StringIO
import ssl

BASE_URL = "https://api.open-meteo.com/v1/forecast"

# Open-Meteo supports up to 16 forecast days; we request exactly 10.
FORECAST_DAYS = 10

DAILY_VARIABLES = [
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "windspeed_10m_max",
    "weathercode",
]

EXIT_OK = 0
EXIT_USER_ERROR = 1   # bad arguments / invalid input
EXIT_API_ERROR = 2    # network / API failure
EXIT_IO_ERROR = 3     # cannot write output file

# WMO Weather Interpretation Codes → human-readable descriptions
# https://open-meteo.com/en/docs#weathervariables

WMO_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight showers",
    81: "Moderate showers",
    82: "Violent showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


# Argument parsing
def parse_args():
    parser = argparse.ArgumentParser(
        description="Retrieve a weather forecast for a geographic location and save it to a file.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    # Required
    parser.add_argument("--lat", type=float, required=True, help="Latitude of the location (e.g. 40.7128)",)
    parser.add_argument("--lon", type=float, required=True, help="Longitude of the location (e.g. -74.0060)",)

    # Optional
    parser.add_argument("--format", choices=["json", "csv"], default="json", dest="fmt", help="Output format: json or csv",)
    parser.add_argument("--output", default="forecast", help="Output file path (extension added automatically if omitted)",)

    return parser.parse_args()


def validate_args(args: argparse.Namespace):
    if not (-90.0 <= args.lat <= 90.0):
        print(f"--lat must be between -90 and 90, got {args.lat}.")
        sys.exit(EXIT_USER_ERROR)
    if not (-180.0 <= args.lon <= 180.0):
        print(f"--lon must be between -180 and 180, got {args.lon}.")
        sys.exit(EXIT_USER_ERROR)


# API layer
def build_url(lat: float, lon: float) -> str:
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": ",".join(DAILY_VARIABLES),
        "forecast_days": FORECAST_DAYS,
        "timezone": "auto",
    }
    return BASE_URL + "?" + urllib.parse.urlencode(params)


def fetch_raw(url: str, timeout: int = 15) -> dict:
    """
    Fetch and parse JSON from *url*. Calls sys.exit on any failure.
    """

    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "weather-forecast-cli/1.0"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        _die(f"API returned HTTP {exc.code}: {exc.reason}.\n Verify that --lat and --lon are valid coordinates.", EXIT_API_ERROR)
    except urllib.error.URLError as exc:
        _die(f"Network error: {exc.reason}.\n  Check your internet connection and try again.", EXIT_API_ERROR)
    except TimeoutError:
        _die(f"Request timed out after {timeout}s. The API did not respond.", EXIT_API_ERROR)

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        _die("Received a non-JSON response from the API. The service may be temporarily unavailable.", EXIT_API_ERROR)

    # Open-Meteo signals errors with an "error" key
    if isinstance(data, dict) and data.get("error"):
        _die(f"API error: {data.get('reason', 'unknown reason')}.", EXIT_API_ERROR)

    return data


# Data transformation
def parse_forecast(raw: dict) -> tuple[dict, list[dict]]:
    """
    Transform the raw API response into (location_meta, forecast_records).

    location_meta  – resolved coordinates, timezone, elevation.
    forecast_records – one dict per day with all forecast fields.
    """
    meta = {
        "latitude": raw.get("latitude"),
        "longitude": raw.get("longitude"),
        "timezone": raw.get("timezone"),
        "timezone_abbreviation": raw.get("timezone_abbreviation"),
        "elevation_m": raw.get("elevation"),
    }

    daily = raw.get("daily", {})
    dates = daily.get("time", [])

    if not dates:
        _die("The API returned no forecast data for this location.\n The coordinates may be over open ocean or otherwise unsupported.", EXIT_API_ERROR)

    records: list[dict] = []
    for i, date in enumerate(dates):
        code = (daily.get("weathercode") or [])[i]
        records.append(
            {
                "date": date,
                "temp_max_c": (daily.get("temperature_2m_max") or [])[i],
                "temp_min_c": (daily.get("temperature_2m_min") or [])[i],
                "precipitation_mm": (daily.get("precipitation_sum") or [])[i],
                "windspeed_max_kmh": (daily.get("windspeed_10m_max") or [])[i],
                "weathercode": code,
                "condition": WMO_CODES.get(code, f"Unknown (code {code})"),
            }
        )

    return meta, records


# Output writers
def write_json(path: Path, meta: dict, records: list[dict]) -> None:
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "forecast_days": len(records),
        "location": meta,
        "forecast": records,
    }
    _write_file(path, json.dumps(payload, indent=2, ensure_ascii=False))


def write_csv(path: Path, records: list[dict]) -> None:
    fieldnames = list(records[0].keys())
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    _write_file(path, buf.getvalue())


def _write_file(path: Path, content: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        _die(f"Cannot write to '{path}': {exc.strerror}.", EXIT_IO_ERROR)


# Helper
def _die(message: str, code: int = EXIT_USER_ERROR) -> None:
    """Print an error message to stderr and exit with the given code."""
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(code)


def main():
    # Parse arguments
    args = parse_args()

    # Validate arguments
    validate_args(args)

    # Resolve output path
    output_path = Path(args.output)
    if output_path.suffix.lower() not in (".json", ".csv"):
        output_path = output_path.with_suffix(f".{args.fmt}")

    # Build URL, fetch raw API response, then parse into structured records
    raw = fetch_raw(build_url(args.lat, args.lon))
    meta, records = parse_forecast(raw)

    # Write results to file in the requested format
    if args.fmt == "json":
        write_json(output_path, meta, records)
    else:
        write_csv(output_path, records)

    print(f"{len(records)}-day forecast saved → {output_path}")
    print(f"Fetching {FORECAST_DAYS}-day forecast  lat={args.lat}, lon={args.lon} …")


if __name__ == '__main__':
    main()

