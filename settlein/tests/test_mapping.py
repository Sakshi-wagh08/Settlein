from unittest.mock import patch


def test_geocode_search_and_reverse_mocked(client):
    mock_fwd = [{
        "formatted_address": "MIT World Peace University, Kothrud, Pune",
        "house_number": "",
        "road": "Paud Road",
        "suburb": "Kothrud",
        "city": "Pune",
        "district": "Pune",
        "state": "Maharashtra",
        "postcode": "411038",
        "country": "India",
        "lat": 18.5177,
        "lng": 73.8151,
        "osm_id": "12345",
        "place_category": "university",
        "geocoding_source": "nominatim",
    }]
    with patch("routes_map.geocode_search", return_value=mock_fwd):
        r = client.get("/api/geocode/search?q=MIT%20WPU")
        assert r.status_code == 200
        assert r.get_json()["results"][0]["suburb"] == "Kothrud"

    # Invalid reverse coords
    assert client.get("/api/geocode/reverse?lat=999&lng=73.8").status_code == 400


def test_route_calculation_validation_and_modes(client):
    # Missing destination
    assert client.post("/api/route/calculate", json={"origin": {"lat": 18.52, "lng": 73.85}}).status_code == 400

    # Same origin and destination
    same = {"lat": 18.5204, "lng": 73.8567}
    assert client.post("/api/route/calculate", json={"origin": same, "destination": same}).status_code == 400

    # Walking route (mocked OSRM)
    mock_road = {
        "mode": "walking",
        "route_source": "calculated_road_route",
        "distance_km": 2.4,
        "duration_mins": 28,
        "geometry": [[18.5204, 73.8567], [18.5074, 73.8077]],
        "instructions": ["Walk along Karve Road"],
    }
    with patch("routes_map.calculate_road_route", return_value=mock_road):
        r = client.post(
            "/api/route/calculate",
            json={
                "origin": {"lat": 18.5204, "lng": 73.8567, "address": "Shivajinagar"},
                "destination": {"lat": 18.5074, "lng": 73.8077, "address": "Kothrud"},
                "mode": "walking",
            },
        )
        assert r.status_code == 200
        assert r.get_json()["routes"][0]["route_source"] == "calculated_road_route"

    # Stored Metro route (e.g. Kothrud/Vanaz to Viman Nagar/Ramwadi)
    r_metro = client.post(
        "/api/route/calculate",
        json={
            "origin": {"lat": 18.5074, "lng": 73.8077, "area": "Kothrud"},
            "destination": {"lat": 18.5679, "lng": 73.9143, "area": "Viman Nagar"},
            "mode": "metro",
        },
    )
    assert r_metro.status_code == 200
