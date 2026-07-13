#!/usr/bin/env python
import math
import requests

API_URL = "https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/{dist}"
MAX_AIRCRAFT = 8
_EARTH_RADIUS_MI = 3958.8
_COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def compass_direction(track):
    """Map a heading in degrees to an 8-point compass string, or None."""
    if track is None:
        return None
    index = int((float(track) % 360) / 45 + 0.5) % 8
    return _COMPASS[index]


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in statute miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return _EARTH_RADIUS_MI * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def format_altitude(alt_baro):
    """adsb.fi alt_baro is feet as int, the string 'ground', or None."""
    if alt_baro is None:
        return "?"
    if isinstance(alt_baro, str) and alt_baro.lower() == "ground":
        return "GND"
    return str(int(alt_baro))


class Flights:
    @staticmethod
    def get_nearby(coords, radius_nm):
        """Return nearest-first list of nearby aircraft dicts, [] on failure.

        coords is [lat, lon]. Each dict: callsign, airline, altitude,
        direction, distance_mi.
        """
        try:
            home_lat, home_lon = coords[0], coords[1]
            url = API_URL.format(lat=home_lat, lon=home_lon, dist=radius_nm)
            response = requests.get(url, timeout=10).json()
            flights = []
            # adsb.fi v2 returns the array under "aircraft"; "ac" is a legacy fallback.
            for ac in response.get("aircraft", response.get("ac", [])):
                callsign = (ac.get("flight") or "").strip() or ac.get("hex", "")
                prefix = callsign[:3]
                airline = prefix if len(prefix) == 3 and prefix.isalpha() else None
                # Show only identifiable carriers; private/GA aircraft (no ICAO
                # airline code, incl. privacy-blocked LADD/PIA jets) are skipped.
                if airline is None:
                    continue
                lat, lon = ac.get("lat"), ac.get("lon")
                if lat is None or lon is None:
                    continue
                alt_baro = ac.get("alt_baro")
                # Skip aircraft on the ground; the ticker is for planes in flight.
                if isinstance(alt_baro, str) and alt_baro.lower() == "ground":
                    continue
                flights.append({
                    "callsign": callsign,
                    "airline": airline,
                    "altitude": format_altitude(alt_baro),
                    "direction": compass_direction(ac.get("track")),
                    "distance_mi": haversine_miles(home_lat, home_lon, lat, lon),
                })
            flights.sort(key=lambda f: f["distance_mi"])
            return flights[:MAX_AIRCRAFT]
        except Exception as e:
            print(e)
            return []
