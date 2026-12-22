"""Open-Meteo client (REQ-36, REQ-40): request, parsing, timeout and every failure as WeatherApiError."""

import json
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from app.weather.client import OpenMeteoClient, WeatherApiError, parse_forecast
from tests.weather.conftest import NEXT_DAYS, open_meteo_answer

Responder = Callable[[BaseHTTPRequestHandler], None]
StartServer = Callable[[Responder], tuple[str, list[str]]]


@pytest.fixture
def server() -> Iterator[StartServer]:
    """A local HTTP server whose answer each test chooses; returns its URL and the request paths it saw."""
    servers: list[ThreadingHTTPServer] = []

    def start(respond: Responder) -> tuple[str, list[str]]:
        paths: list[str] = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                paths.append(self.path)
                respond(self)

            def log_message(self, *_args: Any) -> None:
                pass

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        httpd.daemon_threads = True
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        servers.append(httpd)
        return f"http://127.0.0.1:{httpd.server_address[1]}/v1/forecast", paths

    yield start
    for httpd in servers:
        httpd.shutdown()
        httpd.server_close()


def _json(body: Any, status: int = 200) -> Responder:
    def respond(handler: BaseHTTPRequestHandler) -> None:
        data = json.dumps(body).encode()
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)

    return respond


def test_fetch_asks_for_the_right_data_and_parses_it(server: StartServer) -> None:
    url, paths = server(_json(open_meteo_answer()))

    data = OpenMeteoClient(url, timeout_s=2).fetch(43.39, 22.68)

    query = parse_qs(urlsplit(paths[0]).query)
    assert query["latitude"] == ["43.39"]
    assert query["longitude"] == ["22.68"]
    assert query["current"] == ["temperature_2m,wind_speed_10m,precipitation,visibility,weather_code"]
    assert query["daily"] == ["weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max"]
    assert query["timezone"] == ["Europe/Belgrade"]
    assert query["forecast_days"] == ["4"]
    assert data["current"] == {
        "temperature_c": -4.2,
        "wind_speed_kmh": 38.5,
        "precipitation_mm": 0.4,
        "visibility_m": 1800.0,
        "weather_code": 71,
    }
    assert [day["date"] for day in data["daily"]] == NEXT_DAYS  # today dropped: the next three days (REQ-35)
    assert data["daily"][0] == {
        "date": "2026-12-23",
        "temperature_max_c": -1.0,
        "temperature_min_c": -8.3,
        "precipitation_sum_mm": 6.2,
        "wind_speed_max_kmh": 52.0,
        "weather_code": 73,
    }
    assert data["fetched_at"].endswith("Z")


def test_slow_server_hits_the_timeout(server: StartServer) -> None:
    def slow(handler: BaseHTTPRequestHandler) -> None:
        time.sleep(3)
        _json(open_meteo_answer())(handler)

    url, _ = server(slow)
    started = time.monotonic()

    with pytest.raises(WeatherApiError):
        OpenMeteoClient(url, timeout_s=1).fetch(43.39, 22.68)

    assert time.monotonic() - started < 2.5  # gave up after the timeout, did not wait for the slow answer


@pytest.mark.parametrize("status", [500, 400, 429])
def test_http_errors_become_weather_api_errors(server: StartServer, status: int) -> None:
    url, _ = server(_json({"error": True, "reason": "x"}, status=status))

    with pytest.raises(WeatherApiError, match=f"HTTP {status}"):
        OpenMeteoClient(url, timeout_s=2).fetch(43.39, 22.68)


def test_non_json_answer_is_an_error(server: StartServer) -> None:
    def html(handler: BaseHTTPRequestHandler) -> None:
        handler.send_response(200)
        handler.end_headers()
        handler.wfile.write(b"<html>maintenance</html>")

    url, _ = server(html)

    with pytest.raises(WeatherApiError, match="not JSON"):
        OpenMeteoClient(url, timeout_s=2).fetch(43.39, 22.68)


def test_unreachable_server_is_an_error() -> None:
    with pytest.raises(WeatherApiError):
        OpenMeteoClient("http://127.0.0.1:1/v1/forecast", timeout_s=1).fetch(43.39, 22.68)


def test_missing_visibility_is_none() -> None:
    answer = open_meteo_answer()
    del answer["current"]["visibility"]

    assert parse_forecast(answer)["current"]["visibility_m"] is None


@pytest.mark.parametrize(
    "damage",
    [
        lambda a: a.pop("current"),
        lambda a: a.pop("daily"),
        lambda a: a["current"].update(temperature_2m="cold"),
        lambda a: a["current"].update(weather_code=None),
        lambda a: a["daily"].update(time=["2026-12-22", "2026-12-23"]),
        lambda a: a["daily"]["precipitation_sum"].pop(),
        lambda a: a["daily"]["temperature_2m_max"].__setitem__(1, True),
    ],
)
def test_unexpected_shapes_are_errors(damage: Callable[[dict[str, Any]], object]) -> None:
    answer = open_meteo_answer()
    damage(answer)

    with pytest.raises(WeatherApiError):
        parse_forecast(answer)


def test_answer_that_is_not_an_object_is_an_error() -> None:
    with pytest.raises(WeatherApiError):
        parse_forecast([1, 2, 3])
