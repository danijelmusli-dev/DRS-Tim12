"""Open-Meteo client (REQ-36, REQ-40): request, parsing, timeout and every failure as WeatherApiError."""

import json
import socket
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from app.weather.client import OpenMeteoClient, WeatherApiError, parse_forecast
from tests.weather.conftest import EXTRA_DAY, NEXT_DAYS, TODAY, open_meteo_answer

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
    assert query["forecast_days"] == ["5"]  # today + 3 + one spare day for answers cached before midnight
    assert data["current"] == {
        "temperature_c": -4.2,
        "wind_speed_kmh": 38.5,
        "precipitation_mm": 0.4,
        "visibility_m": 1800.0,
        "weather_code": 71,
    }
    assert [day["date"] for day in data["daily"]] == [TODAY, *NEXT_DAYS, EXTRA_DAY]  # all days; the service picks
    assert data["daily"][1] == {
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
        lambda a: a["daily"].update(time=["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"]),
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


# --- Review of #37 (C3): every broken answer must become WeatherApiError, never a 500 (REQ-44) ------------------


def _raw_server(raw: bytes) -> str:
    """A server that sends ``raw`` bytes as its whole answer, to build broken HTTP that http.server cannot send."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)

    def answer() -> None:
        connection, _ = listener.accept()
        connection.recv(65536)
        connection.sendall(raw)
        connection.close()
        listener.close()

    threading.Thread(target=answer, daemon=True).start()
    return f"http://127.0.0.1:{listener.getsockname()[1]}/v1/forecast"


def _http_200(body: bytes) -> bytes:
    return b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n" % len(body) + body


@pytest.mark.parametrize(
    "raw",
    [
        # chunked body announced as 1 KiB, connection closed after 100 bytes -> http.client.IncompleteRead
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n400\r\n"
        + json.dumps(open_meteo_answer()).encode()[:100],
        b"GARBAGE\r\n\r\n",  # invalid status line -> http.client.BadStatusLine
        _http_200(b"[" * 100_000 + b"]" * 100_000),  # nested deep enough for RecursionError
        _http_200(b"\xff\xfe not utf-8"),
    ],
    ids=["cut-chunked-body", "bad-status-line", "deeply-nested-json", "not-utf8"],
)
def test_broken_http_answers_are_weather_api_errors(raw: bytes) -> None:
    with pytest.raises(WeatherApiError):
        OpenMeteoClient(_raw_server(raw), timeout_s=2).fetch(43.39, 22.68)


@pytest.mark.parametrize(
    ("path", "literal"),
    [
        (("current", "temperature_2m"), "NaN"),  # would be cached and sent to the browser as invalid JSON
        (("current", "wind_speed_10m"), "Infinity"),
        (("current", "weather_code"), "NaN"),
        (("current", "weather_code"), "1e999"),  # parses as infinity
        (("current", "temperature_2m"), "9" * 400),  # float() of it raises OverflowError
        (("current", "weather_code"), "100"),  # not a WMO code
        (("current", "weather_code"), "2.5"),
    ],
)
def test_non_finite_or_out_of_range_numbers_are_weather_api_errors(path: tuple[str, str], literal: str) -> None:
    answer = open_meteo_answer()
    answer[path[0]][path[1]] = "PLACEHOLDER"
    body = json.dumps(answer).replace('"PLACEHOLDER"', literal).encode()

    with pytest.raises(WeatherApiError):
        OpenMeteoClient(_raw_server(_http_200(body)), timeout_s=2).fetch(43.39, 22.68)


def test_a_trickling_server_hits_the_total_deadline(server: StartServer) -> None:
    def trickle(handler: BaseHTTPRequestHandler) -> None:
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.end_headers()
        for _ in range(40):  # each byte well within the per-read timeout, the whole body far beyond it
            handler.wfile.write(b" ")
            handler.wfile.flush()
            time.sleep(0.1)
        handler.wfile.write(json.dumps(open_meteo_answer()).encode())

    url, _ = server(trickle)
    started = time.monotonic()

    with pytest.raises(WeatherApiError):
        OpenMeteoClient(url, timeout_s=1).fetch(43.39, 22.68)

    assert time.monotonic() - started < 2.5
