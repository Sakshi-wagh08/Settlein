from flask import Blueprint, current_app, g, jsonify, request

from data import AREA_COORDS, find_best_routes
from mapping import (
    calculate_road_route,
    geocode_search,
    haversine_km,
    reverse_geocode,
    validate_coords,
)

map_bp = Blueprint("map_bp", __name__)


@map_bp.get("/api/geocode/search")
def api_geocode_search():
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify({"results": []})
    results = geocode_search(
        g.db,
        q,
        current_app.config["NOMINATIM_BASE_URL"],
        current_app.config["NOMINATIM_USER_AGENT"],
        limit=int(request.args.get("limit", 6)),
    )
    return jsonify({"results": results})


@map_bp.get("/api/geocode/reverse")
def api_geocode_reverse():
    try:
        lat, lng = validate_coords(request.args.get("lat"), request.args.get("lng"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    result = reverse_geocode(
        g.db,
        lat,
        lng,
        current_app.config["NOMINATIM_BASE_URL"],
        current_app.config["NOMINATIM_USER_AGENT"],
    )
    return jsonify({"result": result})


def _nearest_area_name(lat: float, lng: float) -> str:
    best_name = "Shivajinagar"
    best_d = 9999.0
    for name, (alat, alng) in AREA_COORDS.items():
        d = haversine_km(lat, lng, alat, alng)
        if d < best_d:
            best_d = d
            best_name = name
    return best_name


@map_bp.post("/api/route/calculate")
def api_route_calculate():
    data = request.get_json(silent=True) or {}
    origin = data.get("origin") or {}
    dest = data.get("destination") or {}
    mode = (data.get("mode") or "walking").strip().lower()

    if "lat" not in origin or "lng" not in origin:
        return jsonify({"error": "Origin coordinates (lat, lng) are required."}), 400
    if "lat" not in dest or "lng" not in dest:
        return jsonify({"error": "Destination coordinates (lat, lng) are required."}), 400

    try:
        olat, olng = validate_coords(origin["lat"], origin["lng"])
        dlat, dlng = validate_coords(dest["lat"], dest["lng"])
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if round(olat, 5) == round(dlat, 5) and round(olng, 5) == round(dlng, 5):
        return jsonify({"error": "Origin and destination cannot be the same location."}), 400

    origin_addr = origin.get("address") or f"{olat:.5f}, {olng:.5f}"
    dest_addr = dest.get("address") or f"{dlat:.5f}, {dlng:.5f}"

    if mode in ("walking", "driving", "cycling"):
        road = calculate_road_route(
            olat, olng, dlat, dlng, mode, current_app.config["OSRM_BASE_URL"]
        )
        return jsonify({
            "origin": {"lat": olat, "lng": olng, "address": origin_addr},
            "destination": {"lat": dlat, "lng": dlng, "address": dest_addr},
            "routes": [road],
        })

    # Metro, Bus, or Combined journey using stored Pune Metro & PMPML datasets
    from_area = origin.get("area") or _nearest_area_name(olat, olng)
    to_area = dest.get("area") or _nearest_area_name(dlat, dlng)
    transit_res = find_best_routes(from_area, to_area, mode="all" if mode == "combined" else mode)
    transit_routes = transit_res.get("routes", []) if isinstance(transit_res, dict) else (transit_res or [])

    if not transit_routes:
        return jsonify({
            "origin": {"lat": olat, "lng": olng, "address": origin_addr},
            "destination": {"lat": dlat, "lng": dlng, "address": dest_addr},
            "routes": [],
            "message": f"No stored {mode} route found between {from_area} and {to_area}. Try walking or driving.",
        }), 200

    formatted = []
    for tr in transit_routes:
        formatted.append({
            "mode": tr.get("type", mode),
            "route_source": "stored_metro_route" if tr.get("type") == "metro" else "stored_bus_corridor",
            "title": tr.get("title", "Transit Route"),
            "distance_km": tr.get("distance_km", haversine_km(olat, olng, dlat, dlng)),
            "duration_mins": tr.get("duration_mins", 25),
            "fare": tr.get("fare", ""),
            "stops": tr.get("stops", []),
            "interchange": tr.get("interchange", ""),
            "geometry": tr.get("coords", [[olat, olng], [dlat, dlng]]),
            "instructions": tr.get("steps", []),
        })

    return jsonify({
        "origin": {"lat": olat, "lng": olng, "address": origin_addr},
        "destination": {"lat": dlat, "lng": dlng, "address": dest_addr},
        "routes": formatted,
    })


@map_bp.get("/api/locations/nearby")
def api_locations_nearby():
    try:
        lat, lng = validate_coords(request.args.get("lat"), request.args.get("lng"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    radius_km = min(50.0, max(0.5, float(request.args.get("radius_km", 3.0))))
    cat = request.args.get("cat", "").strip().lower()

    # Bounding-box pre-filter (~1 deg lat = 111 km)
    dlat = radius_km / 111.0
    dlng = radius_km / 105.0
    where = ["status = 'active'", "lat BETWEEN ? AND ?", "lng BETWEEN ? AND ?"]
    params = [lat - dlat, lat + dlat, lng - dlng, lng + dlng]
    if cat:
        where.append("cat = ?")
        params.append(cat)

    rows = g.db.execute(
        f"SELECT * FROM listings WHERE {' AND '.join(where)}",
        params,
    ).fetchall()

    results = []
    for r in rows:
        d = haversine_km(lat, lng, r["lat"], r["lng"])
        if d <= radius_km:
            item = dict(r)
            item["distance_km"] = d
            results.append(item)

    results.sort(key=lambda x: x["distance_km"])
    return jsonify({"listings": results, "count": len(results), "radius_km": radius_km})
