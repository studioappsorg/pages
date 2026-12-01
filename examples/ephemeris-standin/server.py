"""A stand-in for ephemeralREST, for trying PublishStudio's connections (0.15).

It needs a key, like the real one, and answers the same kind of question: where the Sun, Moon and
planets are on a date. The positions are **approximate** (to about a degree: the planets from JPL's
mean orbital elements, the Moon from the main terms of its theory), which is plenty for trying a
section; the real API is exact.

    python examples/ephemeris-standin/server.py            # http://127.0.0.1:8060, key "demo-key"
    STANDIN_KEY=another python examples/ephemeris-standin/server.py --port 8061

    GET /v1/positions?date=2026-12-01&time=12:00   (header X-API-Key: demo-key)
    → {"date": "2026-12-01", "time": "12:00", "bodies": [
         {"name": "Sun", "glyph": "☉", "longitude": 249.4, "sign": "Sagittarius", "degree": 9.4, "retrograde": false}, …]}

In PublishStudio, Settings → Connections: name `ephemeris`, address `http://127.0.0.1:8060`, key sent in
the header `X-API-Key`, allowed path `/v1/positions`.
"""

from __future__ import annotations

import argparse
import math
import os
from datetime import UTC, date, datetime, time

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Query

SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn",
         "Aquarius", "Pisces"]  # fmt: skip
GLYPHS = {"Sun": "☉", "Moon": "☽", "Mercury": "☿", "Venus": "♀", "Mars": "♂", "Jupiter": "♃", "Saturn": "♄",
          "Uranus": "♅", "Neptune": "♆"}  # fmt: skip

# JPL "Approximate Positions of the Planets" (Standish), 1800–2050: a, e, I, L, long. perihelion,
# long. node, and their rates per century.
ELEMENTS = {
    "Mercury": ((0.38709927, 0.20563593, 7.00497902, 252.25032350, 77.45779628, 48.33076593),
                (0.00000037, 0.00001906, -0.00594749, 149472.67411175, 0.16047689, -0.12534081)),
    "Venus": ((0.72333566, 0.00677672, 3.39467605, 181.97909950, 131.60246718, 76.67984255),
              (0.00000390, -0.00004107, -0.00078890, 58517.81538729, 0.00268329, -0.27769418)),
    "Earth": ((1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0),
              (0.00000562, -0.00004392, -0.01294668, 35999.37244981, 0.32327364, 0.0)),
    "Mars": ((1.52371034, 0.09339410, 1.84969142, -4.55343205, -23.94362959, 49.55953891),
             (0.00001847, 0.00007882, -0.00813131, 19140.30268499, 0.44441088, -0.29257343)),
    "Jupiter": ((5.20288700, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909),
                (-0.00011607, -0.00013253, -0.00183714, 3034.74612775, 0.21252668, 0.20469106)),
    "Saturn": ((9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448),
               (-0.00125060, -0.00050991, 0.00193609, 1222.49362201, -0.41897216, -0.28867794)),
    "Uranus": ((19.18916464, 0.04725744, 0.77263783, 313.23810451, 170.95427630, 74.01692503),
               (-0.00196176, -0.00004397, -0.00242939, 428.48202785, 0.40805281, 0.04240589)),
    "Neptune": ((30.06992276, 0.00859048, 1.77004347, -55.12002969, 44.96476227, 131.78422574),
                (0.00026291, 0.00005105, 0.00035372, 218.45945325, -0.32241464, -0.00508664)),
}  # fmt: skip


def _heliocentric(name: str, t: float) -> tuple[float, float, float]:
    (a0, e0, i0, l0, w0, n0), (da, de, di, dl, dw, dn) = ELEMENTS[name]
    a, e, inc = a0 + da * t, e0 + de * t, math.radians(i0 + di * t)
    mean_l, peri, node = l0 + dl * t, w0 + dw * t, n0 + dn * t
    m = math.radians((mean_l - peri) % 360)
    ecc = m + e * math.sin(m)
    for _ in range(8):
        ecc -= (ecc - e * math.sin(ecc) - m) / (1 - e * math.cos(ecc))
    x, y = a * (math.cos(ecc) - e), a * math.sqrt(1 - e * e) * math.sin(ecc)
    w, o = math.radians(peri - node), math.radians(node)
    xe = (math.cos(w) * math.cos(o) - math.sin(w) * math.sin(o) * math.cos(inc)) * x + (
        -math.sin(w) * math.cos(o) - math.cos(w) * math.sin(o) * math.cos(inc)) * y
    ye = (math.cos(w) * math.sin(o) + math.sin(w) * math.cos(o) * math.cos(inc)) * x + (
        -math.sin(w) * math.sin(o) + math.cos(w) * math.cos(o) * math.cos(inc)) * y
    ze = math.sin(w) * math.sin(inc) * x + math.cos(w) * math.sin(inc) * y
    return xe, ye, ze


def _geocentric(name: str, t: float) -> float:
    earth = _heliocentric("Earth", t)
    if name == "Sun":
        return math.degrees(math.atan2(-earth[1], -earth[0])) % 360
    p = _heliocentric(name, t)
    return math.degrees(math.atan2(p[1] - earth[1], p[0] - earth[0])) % 360


def _moon(d: float) -> float:
    """The Moon's ecliptic longitude from the main periodic terms (days since J2000)."""
    lp = 218.316 + 13.176396 * d
    m = math.radians(134.963 + 13.064993 * d)
    ms = math.radians(357.529 + 0.98560028 * d)
    dd = math.radians(297.850 + 12.190749 * d)
    f = math.radians(93.272 + 13.229350 * d)
    lon = lp + 6.289 * math.sin(m) + 1.274 * math.sin(2 * dd - m) + 0.658 * math.sin(2 * dd) + 0.214 * math.sin(2 * m)
    lon += -0.186 * math.sin(ms) - 0.114 * math.sin(2 * f)
    return lon % 360


def positions(when: datetime) -> list[dict[str, object]]:
    j2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)
    days = (when - j2000).total_seconds() / 86400
    t = days / 36525
    out = []
    for name in GLYPHS:
        lon = _moon(days) if name == "Moon" else _geocentric(name, t)
        later = _moon(days + 0.5) if name == "Moon" else _geocentric(name, t + 0.5 / 36525)
        motion = ((later - lon + 540) % 360) - 180
        out.append({
            "name": name, "glyph": GLYPHS[name], "longitude": round(lon, 2), "sign": SIGNS[int(lon // 30)],
            "degree": round(lon % 30, 1), "retrograde": motion < 0,
        })  # fmt: skip
    return out


def create_app(key: str) -> FastAPI:
    app = FastAPI(title="Ephemeris stand-in", docs_url=None, redoc_url=None)

    @app.get("/v1/positions")
    def get_positions(
        x_api_key: str = Header(default=""),
        on: date | None = Query(default=None, alias="date"),
        at: time = Query(default=time(12, 0), alias="time"),
    ) -> dict[str, object]:
        if x_api_key != key:
            raise HTTPException(401, "A valid X-API-Key header is needed.")
        day = on or datetime.now(UTC).date()
        when = datetime.combine(day, at, tzinfo=UTC)
        return {"date": day.isoformat(), "time": at.strftime("%H:%M"), "approximate": True, "bodies": positions(when)}

    @app.get("/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=8060)
    args = parser.parse_args()
    uvicorn.run(create_app(os.environ.get("STANDIN_KEY", "demo-key")), host="127.0.0.1", port=args.port)
