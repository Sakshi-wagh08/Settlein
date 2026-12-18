import json
import math
import time
import urllib.parse
import urllib.request

from data import AREA_COORDS, BUS_ROUTES, METRO_LINES, find_best_routes

_LAST_NOMINATIM_CALL = 0.0


def validate_coords(lat, lng) -> tuple[float, float]:
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError) as exc:
        raise ValueError("Coordinates must be valid numbers.") from exc
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lng_f <= 180.0):
        raise ValueError("Coordinates out of valid latitude/longitude bounds.")
    return lat_f, lng_f


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 3)


def _respect_nominatim_rate_limit():
    global _LAST_NOMINATIM_CALL
    elapsed = time.time() - _LAST_NOMINATIM_CALL
    if elapsed < 1.0:
        time.sleep(1.0 - elapsed)
    _LAST_NOMINATIM_CALL = time.time()


def _parse_nominatim_item(item: dict) -> dict:
    addr = item.get("address") or {}
    return {
        "formatted_address": item.get("display_name", ""),
        "house_number": addr.get("house_number", ""),
        "road": addr.get("road", ""),
        "suburb": addr.get("suburb") or addr.get("neighbourhood") or addr.get("city_district") or "",
        "city": addr.get("city") or addr.get("town") or addr.get("village") or "Pune",
        "district": addr.get("state_district") or "Pune",
        "state": addr.get("state") or "Maharashtra",
        "postcode": addr.get("postcode", ""),
        "country": addr.get("country") or "India",
        "lat": float(item["lat"]),
        "lng": float(item["lon"]),
        "osm_id": str(item.get("osm_id", "")),
        "place_category": item.get("type") or item.get("class") or "place",
        "geocoding_source": "nominatim",
    }


def geocode_search(conn, query: str, base_url: str, user_agent: str, limit: int = 6) -> list[dict]:
    q = (query or "").strip()
    if not q:
        return []

    cache_key = f"fwd:{q.lower()}:{limit}"
    cached = conn.execute(
        "SELECT response_json, created_at FROM geocoding_cache WHERE query_key=?",
        (cache_key,),
    ).fetchone()
    if cached and (time.time() - cached["created_at"] < 86400 * 7):
        return json.loads(cached["response_json"])

    results = []
    try:
        _respect_nominatim_rate_limit()
        params = urllib.parse.urlencode({
            "q": f"{q}, Pune, Maharashtra, India" if "pune" not in q.lower() else q,
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": limit,
        })
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/search?{params}",
            headers={"User-Agent": user_agent},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            results = [_parse_nominatim_item(item) for item in data]
    except Exception:
        results = []

    # Fallback to local AREA_COORDS / landmarks if Nominatim is unavailable or empty
    if not results:
        ql = q.lower()
        for area, (lat, lng) in AREA_COORDS.items():
            if ql in area.lower():
                results.append({
                    "formatted_address": f"{area}, Pune, Maharashtra, India",
                    "house_number": "",
                    "road": "",
                    "suburb": area,
                    "city": "Pune",
                    "district": "Pune",
                    "state": "Maharashtra",
                    "postcode": "",
                    "country": "India",
                    "lat": lat,
                    "lng": lng,
                    "osm_id": "",
                    "place_category": "locality",
                    "geocoding_source": "local_fallback",
                })

    if results:
        conn.execute(
            """INSERT OR REPLACE INTO geocoding_cache(query_key, query_type, response_json, source, created_at)
               VALUES (?, 'forward', ?, ?, ?)""",
            (cache_key, json.dumps(results), results[0]["geocoding_source"], int(time.time())),
        )
        conn.commit()
    return results[:limit]


def reverse_geocode(conn, lat: float, lng: float, base_url: str, user_agent: str) -> dict:
    lat_f, lng_f = validate_coords(lat, lng)
    cache_key = f"rev:{round(lat_f, 5)}:{round(lng_f, 5)}"
    cached = conn.execute(
        "SELECT response_json, created_at FROM geocoding_cache WHERE query_key=?",
        (cache_key,),
    ).fetchone()
    if cached and (time.time() - cached["created_at"] < 86400 * 7):
        return json.loads(cached["response_json"])

    result = None
    try:
        _respect_nominatim_rate_limit()
        params = urllib.parse.urlencode({
            "lat": lat_f,
            "lon": lng_f,
            "format": "jsonv2",
            "addressdetails": 1,
        })
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/reverse?{params}",
            headers={"User-Agent": user_agent},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if "lat" in data and "lon" in data:
                result = _parse_nominatim_item(data)
    except Exception:
        result = None

    if not result:
        # Nearest local area fallback
        nearest_area = "Pune"
        best_d = 9999.0
        for area, (alat, alng) in AREA_COORDS.items():
            d = haversine_km(lat_f, lng_f, alat, alng)
            if d < best_d:
                best_d = d
                nearest_area = area
        result = {
            "formatted_address": f"Near {nearest_area}, Pune, Maharashtra ({lat_f:.5f}, {lng_f:.5f})",
            "house_number": "",
            "road": "",
            "suburb": nearest_area,
            "city": "Pune",
            "district": "Pune",
            "state": "Maharashtra",
            "postcode": "",
            "country": "India",
            "lat": lat_f,
            "lng": lng_f,
            "osm_id": "",
            "place_category": "coordinates",
            "geocoding_source": "local_fallback",
        }

    conn.execute(
        """INSERT OR REPLACE INTO geocoding_cache(query_key, query_type, response_json, source, created_at)
           VALUES (?, 'reverse', ?, ?, ?)""",
        (cache_key, json.dumps(result), result["geocoding_source"], int(time.time())),
    )
    conn.commit()
    return result


def calculate_road_route(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    mode: str,
    osrm_base_url: str,
) -> dict:
    profile_map = {"walking": "foot", "driving": "car", "cycling": "bike"}
    profile = profile_map.get(mode, "foot")
    try:
        url = (
            f"{osrm_base_url.rstrip('/')}/route/v1/{profile}/"
            f"{origin_lng},{origin_lat};{dest_lng},{dest_lat}"
            "?overview=full&geometries=geojson&steps=true"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "SettleIn-Pune-App/2.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("code") == "Ok" and data.get("routes"):
                r = data["routes"][0]
                coords = [[c[1], c[0]] for c in r["geometry"]["coordinates"]]
                steps = []
                for leg in r.get("legs", []):
                    for st in leg.get("steps", []):
                        name = st.get("name") or "road"
                        dist_m = round(st.get("distance", 0))
                        steps.append(f"Continue on {name} ({dist_m} m)")
                return {
                    "mode": mode,
                    "route_source": "calculated_road_route",
                    "distance_km": round(r["distance"] / 1000.0, 2),
                    "duration_mins": max(1, round(r["duration"] / 60.0)),
                    "geometry": coords,
                    "instructions": steps or [f"Follow {mode} route to destination."],
                }
    except Exception:
        pass

    # Graceful fallback if OSRM is unavailable
    dist_km = haversine_km(origin_lat, origin_lng, dest_lat, dest_lng)
    speed_kmh = {"walking": 4.8, "cycling": 15.0, "driving": 28.0}.get(mode, 5.0)
    dur_mins = max(1, round((dist_km / speed_kmh) * 60))
    return {
        "mode": mode,
        "route_source": "estimated_fallback",
        "distance_km": dist_km,
        "duration_mins": dur_mins,
        "geometry": [[origin_lat, origin_lng], [dest_lat, dest_lng]],
        "instructions": [
            f"Estimated {mode} distance: {dist_km} km (~{dur_mins} mins). Live road geometry unavailable."
        ],
    }
