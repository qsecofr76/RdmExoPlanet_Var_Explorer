import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

EXOCLOCK_URL = "https://www.exoclock.space/database/planets_json"


def _get_cache_file() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
        candidate = base / "exoclock_cache.json"
        try:
            if base.exists() and os.access(base, os.W_OK):
                return candidate
        except OSError:
            pass
        app_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RDMExoPlanetExplorer"
        app_dir.mkdir(parents=True, exist_ok=True)
        return app_dir / "exoclock_cache.json"
    return Path(__file__).parent / "exoclock_cache.json"


CACHE_FILE = _get_cache_file()

# Default coordinates: Pordenone, Italy
DEFAULT_LAT = 45.9569
DEFAULT_LON = 12.6605
DEFAULT_LOCATION = "Pordenone, IT"


def get_local_tz():
    return datetime.now().astimezone().tzinfo


def dt_to_jd(dt: datetime) -> float:
    dt_utc = dt.astimezone(timezone.utc)
    y, m, d = dt_utc.year, dt_utc.month, dt_utc.day
    h = dt_utc.hour + dt_utc.minute / 60.0 + dt_utc.second / 3600.0
    if m <= 2:
        y -= 1
        m += 12
    A = y // 100
    B = 2 - A + A // 4
    return (
        int(365.25 * (y + 4716))
        + int(30.6001 * (m + 1))
        + d
        + h / 24.0
        + B
        - 1524.5
    )


def jd_to_dt(jd: float) -> datetime:
    jd = jd + 0.5
    Z = int(jd)
    F = jd - Z
    if Z < 2299161:
        A = Z
    else:
        alpha = int((Z - 1867216.25) / 36524.25)
        A = Z + 1 + alpha - alpha // 4
    B = A + 1524
    C = int((B - 122.1) / 365.25)
    D = int(365.25 * C)
    E = int((B - D) / 30.6001)
    day = B - D - int(30.6001 * E) + F
    month = E - 1 if E < 14 else E - 13
    year = C - 4716 if month > 2 else C - 4715
    d_int = int(day)
    rem = (day - d_int) * 24.0
    h = int(rem)
    rem = (rem - h) * 60.0
    mi = int(rem)
    s = int((rem - mi) * 60.0)
    return datetime(year, month, d_int, h, mi, s, tzinfo=timezone.utc)


def parse_ra_deg(ra_str: str) -> float:
    parts = ra_str.strip().split(":")
    h, m, s = float(parts[0]), float(parts[1]), float(parts[2])
    return (h + m / 60.0 + s / 3600.0) * 15.0


def parse_dec_deg(dec_str: str) -> float:
    dec_str = dec_str.strip()
    sign = -1.0 if dec_str.startswith("-") else 1.0
    dec_str = dec_str.lstrip("+-")
    parts = dec_str.split(":")
    d, m, s = float(parts[0]), float(parts[1]), float(parts[2])
    return sign * (d + m / 60.0 + s / 3600.0)


def alt_az(ra_deg: float, dec_deg: float, jd: float, lat_deg: float, lon_deg: float):
    T = (jd - 2451545.0) / 36525.0
    gmst = (
        280.46061837
        + 360.98564736629 * (jd - 2451545.0)
        + 0.000387933 * T**2
        - T**3 / 38710000.0
    )
    lst = (gmst + lon_deg) % 360.0
    ha = math.radians((lst - ra_deg) % 360.0)
    lat = math.radians(lat_deg)
    dec = math.radians(dec_deg)
    sin_alt = math.sin(dec) * math.sin(lat) + math.cos(dec) * math.cos(lat) * math.cos(ha)
    sin_alt = max(-1.0, min(1.0, sin_alt))
    alt = math.degrees(math.asin(sin_alt))
    cos_az = (math.sin(dec) - math.sin(lat) * sin_alt) / (
        math.cos(lat) * math.cos(math.radians(alt)) + 1e-12
    )
    cos_az = max(-1.0, min(1.0, cos_az))
    az = math.degrees(math.acos(cos_az))
    if math.sin(ha) > 0:
        az = 360.0 - az
    return alt, az


def sun_ra_dec(jd: float):
    """Approximate Sun RA/Dec (degrees) for twilight calculation (~0.01 deg accuracy)."""
    n = jd - 2451545.0
    L = (280.460 + 0.9856474 * n) % 360.0
    g = math.radians((357.528 + 0.9856003 * n) % 360.0)
    lam = math.radians(L + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 0.0000004 * n)
    ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))) % 360.0
    dec = math.degrees(math.asin(math.sin(eps) * math.sin(lam)))
    return ra, dec


def compute_night_window(date_local: datetime, lat_deg: float, lon_deg: float):
    """
    Compute evening astronomical twilight (Sun alt < -12 deg, nautical) to morning twilight
    for the night starting on `date_local` (at 12:00 local time -> next day 12:00).
    Returns (start_utc, end_utc).
    """
    tz = get_local_tz()
    noon = datetime(date_local.year, date_local.month, date_local.day, 12, 0, 0, tzinfo=tz)
    t_start = None
    t_end = None
    # Sample every 5 minutes over 24 hours
    for step in range(0, 24 * 12 + 1):
        t = noon + timedelta(minutes=step * 5)
        jd = dt_to_jd(t)
        s_ra, s_dec = sun_ra_dec(jd)
        s_alt, _ = alt_az(s_ra, s_dec, jd, lat_deg, lon_deg)
        if s_alt <= -12.0:
            if t_start is None:
                t_start = t
            t_end = t
    if t_start is None or t_end is None:
        # Fallback for polar summer
        t_start = noon + timedelta(hours=8)
        t_end = noon + timedelta(hours=18)
    return t_start.astimezone(timezone.utc), t_end.astimezone(timezone.utc)


def compute_sunset(date_local: datetime, lat_deg: float, lon_deg: float) -> datetime:
    """Compute approximate sunset (Sun alt <= -0.83 deg) on `date_local` in local timezone."""
    tz = get_local_tz()
    noon = datetime(date_local.year, date_local.month, date_local.day, 12, 0, 0, tzinfo=tz)
    for step in range(0, 12 * 12 + 1):
        t = noon + timedelta(minutes=step * 5)
        jd = dt_to_jd(t)
        s_ra, s_dec = sun_ra_dec(jd)
        s_alt, _ = alt_az(s_ra, s_dec, jd, lat_deg, lon_deg)
        if s_alt <= -0.83:
            return t
    return noon + timedelta(hours=6)


# Curated catalog of fast-oscillating variable stars (HADS / SX Phoenicis, P <= 4.5h)
FAST_VARIABLES = [
    {"name": "DY Peg",    "ra_j2000": "23:08:51.2", "dec_j2000": "+17:12:56", "period_h": 1.750, "mag_min": 10.00, "mag_max": 10.56, "amp": 0.54, "type": "SX Phe / HADS", "notes": "La classica variabile rapida amatoriale"},
    {"name": "GP And",    "ra_j2000": "00:55:18.2", "dec_j2000": "+23:09:49", "period_h": 1.888, "mag_min": 10.42, "mag_max": 11.05, "amp": 0.63, "type": "HADS",          "notes": "Ampia variazione, ottima in autunno/inverno"},
    {"name": "CY Aqr",    "ra_j2000": "22:37:47.9", "dec_j2000": "+01:32:04", "period_h": 1.465, "mag_min": 10.42, "mag_max": 11.16, "amp": 0.71, "type": "SX Phe / HADS", "notes": "Rapidissima e molto ampia"},
    {"name": "XX Cyg",    "ra_j2000": "20:03:16.4", "dec_j2000": "+58:57:17", "period_h": 3.237, "mag_min": 11.28, "mag_max": 12.13, "amp": 0.80, "type": "SX Phe / HADS", "notes": "Ampiezza enorme (0.8 mag), circumpolare"},
    {"name": "V2455 Cyg", "ra_j2000": "21:29:15.1", "dec_j2000": "+46:39:15", "period_h": 2.261, "mag_min": 8.60,  "mag_max": 9.05,  "amp": 0.45, "type": "HADS",          "notes": "Molto luminosa, ideale per piccoli telescopi"},
    {"name": "BL Cam",    "ra_j2000": "03:47:19.9", "dec_j2000": "+63:22:43", "period_h": 0.938, "mag_min": 12.92, "mag_max": 13.27, "amp": 0.35, "type": "SX Phe",        "notes": "Ultra-rapida: 1 ciclo completo in 56 minuti!"},
    {"name": "SZ Lyn",    "ra_j2000": "08:09:35.7", "dec_j2000": "+44:28:18", "period_h": 2.893, "mag_min": 9.08,  "mag_max": 9.72,  "amp": 0.51, "type": "HADS",          "notes": "Brillante e con effetto luce-tempo noto"},
    {"name": "BE Lyn",    "ra_j2000": "09:18:17.2", "dec_j2000": "+46:09:11", "period_h": 2.301, "mag_min": 8.60,  "mag_max": 8.99,  "amp": 0.39, "type": "HADS",          "notes": "Stella brillante, ciclo di 2h 18m"},
    {"name": "AD CMi",    "ra_j2000": "07:52:47.2", "dec_j2000": "+01:35:51", "period_h": 2.951, "mag_min": 9.21,  "mag_max": 9.51,  "amp": 0.30, "type": "HADS",          "notes": "Buona stella invernale equatoriale"},
    {"name": "VZ Cnc",    "ra_j2000": "08:40:52.1", "dec_j2000": "+09:49:27", "period_h": 4.281, "mag_min": 7.18,  "mag_max": 7.91,  "amp": 0.67, "type": "HADS",          "notes": "Luminosissima (V~7.5), doppia modalità"},
    {"name": "EH Lib",    "ra_j2000": "14:58:55.9", "dec_j2000": "-00:56:53", "period_h": 2.122, "mag_min": 9.35,  "mag_max": 10.08, "amp": 0.50, "type": "HADS",          "notes": "Primaverile, rapida e ampia"},
    {"name": "YZ Boo",    "ra_j2000": "15:24:07.0", "dec_j2000": "+36:52:01", "period_h": 2.498, "mag_min": 10.30, "mag_max": 10.80, "amp": 0.45, "type": "HADS",          "notes": "Primaverile/estiva, alta sull'orizzonte"},
    {"name": "AE UMa",    "ra_j2000": "09:36:53.2", "dec_j2000": "+44:04:00", "period_h": 2.064, "mag_min": 10.86, "mag_max": 11.52, "amp": 0.66, "type": "SX Phe / HADS", "notes": "Doppia modalità, forte ampiezza"},
    {"name": "GW UMa",    "ra_j2000": "10:15:35.0", "dec_j2000": "+47:28:15", "period_h": 4.877, "mag_min": 9.65,  "mag_max": 10.10, "amp": 0.45, "type": "HADS",          "notes": "Circumpolare, invernale/primaverile"},
]


def compute_fast_variables(date_local: datetime, lat_deg: float, lon_deg: float, min_alt_deg: float = 20.0):
    """Evaluate fast-oscillating variable stars in the 3-hour window starting 45m after sunset."""
    sunset = compute_sunset(date_local, lat_deg, lon_deg)
    t0 = sunset + timedelta(minutes=45)  # ~end of civil/nautical twilight
    t1 = t0 + timedelta(hours=1)
    t2 = t0 + timedelta(hours=2)
    t3 = t0 + timedelta(hours=3)

    out = []
    for s in FAST_VARIABLES:
        ra_deg = parse_ra_deg(s["ra_j2000"])
        dec_deg = parse_dec_deg(s["dec_j2000"])
        a0, z0 = alt_az(ra_deg, dec_deg, dt_to_jd(t0), lat_deg, lon_deg)
        a1, z1 = alt_az(ra_deg, dec_deg, dt_to_jd(t1), lat_deg, lon_deg)
        a2, z2 = alt_az(ra_deg, dec_deg, dt_to_jd(t2), lat_deg, lon_deg)
        a3, z3 = alt_az(ra_deg, dec_deg, dt_to_jd(t3), lat_deg, lon_deg)
        max_alt = max(a0, a1, a2, a3)
        if max_alt < min_alt_deg:
            continue
        item = dict(s)
        item.update(
            {
                "ra_deg": ra_deg,
                "dec_deg": dec_deg,
                "alt_0": a0,
                "alt_1": a1,
                "alt_2": a2,
                "alt_3": a3,
                "az_0": z0,
                "az_3": z3,
                "max_alt": max_alt,
                "t_start": t0,
                "t_end": t3,
                "sunset": sunset,
                "dur_str": format_duration(s["period_h"]),
            }
        )
        out.append(item)
    out.sort(key=lambda x: x["max_alt"], reverse=True)
    return out, sunset, t0, t3


# Bright reference stars (RA deg, Dec deg) for orientation on the enlarged sky map
BRIGHT_STARS = [
    ("Polare", 37.95, 89.26),
    ("Sirio", 101.29, -16.72),
    ("Arturo", 213.92, 19.18),
    ("Vega", 279.23, 38.78),
    ("Capella", 79.17, 46.00),
    ("Rigel", 78.63, -8.20),
    ("Procione", 114.83, 5.22),
    ("Betelgeuse", 88.79, 7.41),
    ("Altair", 297.70, 8.87),
    ("Aldebaran", 68.98, 16.51),
    ("Spica", 201.30, -11.16),
    ("Antares", 247.35, -26.43),
    ("Polluce", 116.33, 28.03),
    ("Fomalhaut", 344.41, -29.62),
    ("Deneb", 310.36, 45.28),
    ("Regolo", 152.09, 11.97),
    ("Mirfak", 51.08, 49.86),
    ("Dubhe", 165.93, 61.75),
    ("Alpheratz", 2.10, 29.09),
    ("Schedar", 10.13, 56.54),
]


def load_catalog(force_refresh: bool = False):
    """Load ExoClock planets JSON from cache or download fresh copy."""
    if not force_refresh and CACHE_FILE.exists():
        # Refresh automatically if cache is older than 7 days
        age_days = (datetime.now().timestamp() - CACHE_FILE.stat().st_mtime) / 86400.0
        if age_days < 7.0:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f), False

    req = urllib.request.Request(
        EXOCLOCK_URL,
        headers={"User-Agent": "RDMExoPlanetExplorer/1.0"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        raw = resp.read().decode("utf-8")
    data = json.loads(raw)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data, True


def format_duration(hours: float) -> str:
    total_min = int(round(hours * 60))
    h, m = divmod(total_min, 60)
    return f"{h}h {m:02d}m"


def compute_transits(
    catalog: dict,
    date_local: datetime,
    lat_deg: float,
    lon_deg: float,
    min_depth_mmag: float = 10.0,
    max_mag: float = 15.0,
    min_alt_deg: float = 20.0,
    only_complete: bool = False,
):
    tz = get_local_tz()
    win_start_utc, win_end_utc = compute_night_window(date_local, lat_deg, lon_deg)
    jd_start = dt_to_jd(win_start_utc)
    jd_end = dt_to_jd(win_end_utc)

    results = []
    for name, p in catalog.items():
        t0 = p.get("t0_bjd_tdb")
        per = p.get("period_days")
        dur_h = p.get("duration_hours")
        depth_mmag = p.get("depth_r_mmag")
        if t0 is None or per is None or dur_h is None or depth_mmag is None:
            continue
        if depth_mmag < min_depth_mmag:
            continue

        mag = p.get("v_mag")
        if mag is None:
            mag = p.get("gaia_g_mag")
        if mag is None:
            mag = p.get("r_mag")
        if mag is not None and mag > max_mag:
            continue

        n_start = math.floor((jd_start - t0) / per)
        n_end = math.ceil((jd_end - t0) / per)
        for n in range(n_start, n_end + 1):
            t_mid = t0 + n * per
            t_ing = t_mid - (dur_h / 2.0) / 24.0
            t_egr = t_mid + (dur_h / 2.0) / 24.0

            if only_complete:
                if not (t_ing >= jd_start and t_egr <= jd_end):
                    continue
            else:
                if not (t_egr > jd_start and t_ing < jd_end):
                    continue

            ra_deg = parse_ra_deg(p["ra_j2000"])
            dec_deg = parse_dec_deg(p["dec_j2000"])
            alt_ing, _ = alt_az(ra_deg, dec_deg, t_ing, lat_deg, lon_deg)
            alt_mid, _ = alt_az(ra_deg, dec_deg, t_mid, lat_deg, lon_deg)
            alt_egr, _ = alt_az(ra_deg, dec_deg, t_egr, lat_deg, lon_deg)

            if only_complete:
                if min(alt_ing, alt_mid, alt_egr) < min_alt_deg:
                    continue
            else:
                if max(alt_ing, alt_mid, alt_egr) < min_alt_deg:
                    continue

            depth_pct = (1.0 - 10 ** (-depth_mmag / 2500.0)) * 100.0
            dt_ing_loc = jd_to_dt(t_ing).astimezone(tz)
            dt_mid_loc = jd_to_dt(t_mid).astimezone(tz)
            dt_egr_loc = jd_to_dt(t_egr).astimezone(tz)

            results.append(
                {
                    "name": name,
                    "depth_mmag": float(depth_mmag),
                    "depth_pct": depth_pct,
                    "mag": float(mag) if mag is not None else 99.9,
                    "t_ing_dt": dt_ing_loc,
                    "t_mid_dt": dt_mid_loc,
                    "t_egr_dt": dt_egr_loc,
                    "t_ing_jd": t_ing,
                    "t_mid_jd": t_mid,
                    "t_egr_jd": t_egr,
                    "dur_h": float(dur_h),
                    "dur_str": format_duration(float(dur_h)),
                    "period_days": float(per),
                    "alt_ing": alt_ing,
                    "alt_mid": alt_mid,
                    "alt_egr": alt_egr,
                    "ra_j2000": p["ra_j2000"],
                    "dec_j2000": p["dec_j2000"],
                    "ra_deg": ra_deg,
                    "dec_deg": dec_deg,
                    "priority": p.get("priority", ""),
                }
            )

    results.sort(key=lambda x: x["depth_mmag"], reverse=True)
    return results, win_start_utc.astimezone(tz), win_end_utc.astimezone(tz)
