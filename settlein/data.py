# Sample data & Pune transit network for SettleIn

AREA_COORDS = {
    "Kothrud": (18.5074, 73.8077),
    "Viman Nagar": (18.5679, 73.9143),
    "Shivajinagar": (18.5308, 73.8475),
    "Hinjewadi": (18.5913, 73.7389),
    "Baner": (18.5590, 73.7868),
    "Kharadi": (18.5515, 73.9348),
    "Wakad": (18.5987, 73.7607),
    "Deccan": (18.5167, 73.8416),
    "Karve Nagar": (18.4905, 73.8142),
    "Camp": (18.5289, 73.8744),
    "Swargate": (18.5018, 73.8636),
    "Yerwada": (18.5524, 73.9014),
    "Katraj": (18.4529, 73.8652),
    "Kondhwa": (18.4695, 73.8890),
    "Sadashiv Peth": (18.5072, 73.8478),
    "Kasba Peth": (18.5195, 73.8553),
    "Hadapsar": (18.5089, 73.9260),
    "Pimpri": (18.6298, 73.7997),
    "Aundh": (18.5580, 73.8075),
    "Bavdhan": (18.5135, 73.7785),
}

# (cat, name, area, price, unit, rating, info, lat, lng)
LISTINGS = [
    ("pg", "Green Valley PG", "Kothrud", 6500, "month", 4.5, "Girls PG, 2 sharing, AC, WiFi, near COEP & Vanaz Metro", 18.5074, 73.8077),
    ("pg", "Sunrise Apartments", "Viman Nagar", 12000, "month", 4.3, "1BHK flat, fully furnished, WiFi, near Symbiosis Viman Nagar", 18.5679, 73.9143),
    ("pg", "Royal Boys PG", "Shivajinagar", 5500, "month", 4.1, "Boys PG, 3 sharing, mess available, near Fergusson College", 18.5308, 73.8475),
    ("pg", "Campus Nest Hostel", "Hinjewadi", 7000, "month", 4.2, "Boys PG, 2 sharing, WiFi, near Rajiv Gandhi IT Park", 18.5913, 73.7389),
    ("pg", "Lotus Ladies PG", "Baner", 8000, "month", 4.4, "Girls PG, single room, AC, WiFi, near Baner Road", 18.5590, 73.7868),
    ("pg", "Scholar Stay", "Kharadi", 9000, "month", 4.0, "Boys PG, 2 sharing, AC, WiFi, near EON IT Park", 18.5515, 73.9348),
    ("pg", "Maple Residency", "Wakad", 6000, "month", 4.2, "Girls PG, 3 sharing, mess available, near MIT-WPU shuttle", 18.5987, 73.7607),
    ("pg", "Deccan Student Home", "Deccan", 5000, "month", 3.9, "Boys PG, 3 sharing, near FC Road and SPPU bus", 18.5167, 73.8416),
    ("pg", "Sai Boys Hostel", "Katraj", 4800, "month", 4.5, "Boys PG, 2 & 3 sharing, WiFi, study hall, near Bharati Vidyapeeth", 18.4550, 73.8540),
    ("mess", "Shree Sai Mess", "Kothrud", 2500, "month", 4.6, "Veg and non-veg, home style, unlimited thali, near COEP", 18.5089, 73.8070),
    ("mess", "Aahar Tiffin Service", "Karve Nagar", 45, "meal", 4.4, "Tiffin, pure veg, home delivery for bachelors", 18.4905, 73.8142),
    ("mess", "Maa Annapurna Mess", "Shivajinagar", 2800, "month", 4.3, "South Indian and North Indian, veg, lunch & dinner", 18.5314, 73.8446),
    ("mess", "Spice Route Mess", "Hinjewadi", 3200, "month", 4.1, "Non-veg, veg, unlimited thali, IT park tiffin", 18.5902, 73.7380),
    ("mess", "Gharcha Dabba", "Viman Nagar", 3000, "month", 4.5, "Veg, Maharashtrian home food, tiffin & dine-in", 18.5662, 73.9135),
    ("mess", "Annapurna Katraj Mess", "Katraj", 2400, "month", 4.4, "Veg student mess, 2 meals daily, hygienic kitchen", 18.4525, 73.8585),
    ("travel", "Shivajinagar Bus Stand (PMPML)", "Shivajinagar", 20, "trip", 4.2, "Major city bus hub, routes to Hinjewadi, Kothrud, Swargate, Katraj", 18.5300, 73.8478),
    ("travel", "Pune Metro Aqua Line - Vanaz", "Kothrud", 20, "trip", 4.5, "Metro Aqua Line terminal, Vanaz to Ramwadi via Deccan & Civil Court", 18.5074, 73.8077),
    ("travel", "Pune Metro Civil Court Interchange", "Shivajinagar", 20, "trip", 4.6, "Central metro interchange connecting Purple Line & Aqua Line", 18.5262, 73.8543),
    ("travel", "Pune Railway Station", "Camp", 30, "trip", 4.0, "Trains, Aqua Line Metro station, PMPML buses & autos", 18.5289, 73.8744),
    ("travel", "Swargate Bus and Metro Hub", "Swargate", 25, "trip", 4.1, "PMPML and MSRTC buses, Purple Line Metro terminal to Katraj/PCMC", 18.5018, 73.8636),
    ("essentials", "FreshMart Grocery", "Kothrud", 0, "", 4.3, "Daily groceries, student budget packs, open till 10 PM", 18.5058, 73.8100),
    ("essentials", "MedPlus Pharmacy", "Baner", 0, "", 4.4, "24x7 medical store & pharmacy essentials", 18.5603, 73.7845),
    ("essentials", "Student Stationery Hub", "Deccan", 0, "", 4.1, "Stationery, cheap printouts, second-hand books, near FC Road", 18.5180, 73.8420),
    ("essentials", "Croma Electronics", "Viman Nagar", 0, "", 4.2, "Electronics, laptops, chargers, Phoenix Marketcity", 18.5619, 73.9169),
    ("essentials", "Katraj Super Market", "Katraj", 0, "", 4.2, "Budget groceries, utensils & hostel starter kits", 18.4545, 73.8630),
    ("places", "Cafe Goodluck", "Deccan", 350, "visit", 4.4, "Iconic student cafe, bun maska & cheap bites, near FC Road", 18.5167, 73.8396),
    ("places", "Phoenix Marketcity", "Viman Nagar", 0, "", 4.5, "Mall, food court, cinema, shopping", 18.5619, 73.9169),
    ("places", "Sassoon General Hospital", "Camp", 0, "", 4.0, "Government hospital, 24x7 emergency care", 18.5286, 73.8714),
    ("places", "Saras Baug", "Sadashiv Peth", 0, "", 4.4, "Garden and park, peaceful evening walks", 18.5017, 73.8556),
    ("places", "Shaniwar Wada", "Kasba Peth", 25, "visit", 4.4, "Historic fort, explore old Pune city", 18.5195, 73.8553),
    ("places", "Aga Khan Palace", "Yerwada", 25, "visit", 4.5, "Heritage palace and gardens", 18.5524, 73.9014),
    ("services", "QuickWash Laundry", "Kothrud", 60, "kg", 4.3, "Laundry, ironing, hostel pickup and drop", 18.5081, 73.8120),
    ("services", "RideEasy Bike Rental", "Shivajinagar", 300, "day", 4.2, "Bike and scooter rental, daily and weekly student plans", 18.5320, 73.8490),
    ("services", "FixIt Laptop Repair", "Deccan", 499, "visit", 4.1, "On-site laptop repair & SSD upgrades, from Rs 499", 18.5170, 73.8430),
    ("services", "Snap Studio", "Baner", 999, "visit", 4.0, "Photography, student ID, passport & resume photos", 18.5611, 73.7800),
]

# Pune Metro Lines & Stations with coordinates
METRO_LINES = {
    "Purple Line": [
        {"name": "PCMC", "area": "Pimpri", "lat": 18.6298, "lng": 73.7997},
        {"name": "Sant Tukaram Nagar", "area": "Pimpri", "lat": 18.6195, "lng": 73.8090},
        {"name": "Bhosari (Nashik Phata)", "area": "Pimpri", "lat": 18.6062, "lng": 73.8194},
        {"name": "Kasarwadi", "area": "Pimpri", "lat": 18.5985, "lng": 73.8227},
        {"name": "Phugewadi", "area": "Pimpri", "lat": 18.5902, "lng": 73.8260},
        {"name": "Dapodi", "area": "Pimpri", "lat": 18.5800, "lng": 73.8318},
        {"name": "Bopodi", "area": "Aundh", "lat": 18.5692, "lng": 73.8364},
        {"name": "Khadki", "area": "Shivajinagar", "lat": 18.5594, "lng": 73.8411},
        {"name": "Range Hill", "area": "Shivajinagar", "lat": 18.5457, "lng": 73.8452},
        {"name": "Shivajinagar", "area": "Shivajinagar", "lat": 18.5323, "lng": 73.8494},
        {"name": "Civil Court", "area": "Shivajinagar", "lat": 18.5262, "lng": 73.8543, "interchange": True},
        {"name": "Kasba Peth", "area": "Kasba Peth", "lat": 18.5205, "lng": 73.8576},
        {"name": "Mandai", "area": "Sadashiv Peth", "lat": 18.5136, "lng": 73.8572},
        {"name": "Swargate", "area": "Swargate", "lat": 18.5018, "lng": 73.8636},
    ],
    "Aqua Line": [
        {"name": "Vanaz", "area": "Kothrud", "lat": 18.5074, "lng": 73.8012},
        {"name": "Anand Nagar", "area": "Kothrud", "lat": 18.5082, "lng": 73.8118},
        {"name": "Ideal Colony", "area": "Kothrud", "lat": 18.5088, "lng": 73.8205},
        {"name": "Nal Stop", "area": "Karve Nagar", "lat": 18.5094, "lng": 73.8312},
        {"name": "Garware College", "area": "Deccan", "lat": 18.5117, "lng": 73.8384},
        {"name": "Deccan Gymkhana", "area": "Deccan", "lat": 18.5167, "lng": 73.8416},
        {"name": "Chhatrapati Sambhaji Udyan", "area": "Deccan", "lat": 18.5215, "lng": 73.8461},
        {"name": "PMC", "area": "Shivajinagar", "lat": 18.5240, "lng": 73.8520},
        {"name": "Civil Court", "area": "Shivajinagar", "lat": 18.5262, "lng": 73.8543, "interchange": True},
        {"name": "Mangalwar Peth", "area": "Camp", "lat": 18.5280, "lng": 73.8630},
        {"name": "Pune Railway Station", "area": "Camp", "lat": 18.5289, "lng": 73.8744},
        {"name": "Ruby Hall Clinic", "area": "Camp", "lat": 18.5328, "lng": 73.8794},
        {"name": "Bund Garden", "area": "Yerwada", "lat": 18.5396, "lng": 73.8861},
        {"name": "Yerwada", "area": "Yerwada", "lat": 18.5524, "lng": 73.8965},
        {"name": "Kalyani Nagar", "area": "Viman Nagar", "lat": 18.5540, "lng": 73.9036},
        {"name": "Ramwadi", "area": "Viman Nagar", "lat": 18.5608, "lng": 73.9140},
    ],
}

# PMPML City Bus routes serving key bachelor/student/IT areas
BUS_ROUTES = [
    {
        "route_no": "11 / 24",
        "name": "Katraj - Swargate - Shivajinagar",
        "areas": ["Katraj", "Sadashiv Peth", "Swargate", "Deccan", "Shivajinagar"],
        "fare": "Rs 15 - 25",
        "frequency": "Every 8 mins",
        "duration_min": 35,
        "notes": "Most frequent student corridor from Katraj & Bharati Vidyapeeth to Swargate Metro & Shivajinagar.",
    },
    {
        "route_no": "100 / 115",
        "name": "Ma Na Pa / Shivajinagar - Hinjewadi Phase 1-3",
        "areas": ["Shivajinagar", "Deccan", "Aundh", "Baner", "Wakad", "Hinjewadi"],
        "fare": "Rs 25 - 40",
        "frequency": "Every 12 mins",
        "duration_min": 50,
        "notes": "Direct IT park express bus connecting Shivajinagar, University Circle, Baner, Wakad & Hinjewadi.",
    },
    {
        "route_no": "108 / 148",
        "name": "Kothrud Depot - Deccan - Pune Station - Viman Nagar",
        "areas": ["Kothrud", "Karve Nagar", "Deccan", "Shivajinagar", "Camp", "Yerwada", "Viman Nagar"],
        "fare": "Rs 20 - 35",
        "frequency": "Every 15 mins",
        "duration_min": 45,
        "notes": "Great east-west link; Aqua Line Metro (Vanaz to Ramwadi) covers the same route faster.",
    },
    {
        "route_no": "158 / 204",
        "name": "Swargate - Camp - Yerwada - Kharadi / Hadapsar",
        "areas": ["Swargate", "Camp", "Yerwada", "Viman Nagar", "Kharadi", "Hadapsar"],
        "fare": "Rs 20 - 35",
        "frequency": "Every 15 mins",
        "duration_min": 40,
        "notes": "Connects central hubs to EON IT Park Kharadi & Hadapsar.",
    },
    {
        "route_no": "21 / 94",
        "name": "Kothrud / Karve Nagar - Warje - Katraj",
        "areas": ["Kothrud", "Karve Nagar", "Bavdhan", "Katraj", "Kondhwa"],
        "fare": "Rs 15 - 25",
        "frequency": "Every 20 mins",
        "duration_min": 35,
        "notes": "Direct southern bypass bus avoiding city traffic.",
    },
    {
        "route_no": "Metro Feeder F1",
        "name": "Vanaz Metro - Bavdhan / Hinjewadi Connector",
        "areas": ["Kothrud", "Bavdhan", "Baner", "Wakad", "Hinjewadi"],
        "fare": "Rs 15 - 25",
        "frequency": "Every 15 mins",
        "duration_min": 35,
        "notes": "PMPML AC feeder connecting Aqua Line Vanaz Metro to Bavdhan, Baner & Hinjewadi.",
    },
    {
        "route_no": "Metro Feeder F2",
        "name": "Ramwadi Metro - Viman Nagar - Kharadi EON",
        "areas": ["Viman Nagar", "Kharadi", "Yerwada"],
        "fare": "Rs 10 - 20",
        "frequency": "Every 10 mins",
        "duration_min": 20,
        "notes": "Last-mile shuttle from Ramwadi Metro Station to Symbiosis Viman Nagar & Kharadi IT Parks.",
    },
]


def _station_for_area(area):
    area_low = area.lower()
    for line_name, stations in METRO_LINES.items():
        for idx, st in enumerate(stations):
            if st["area"].lower() == area_low or st["name"].lower() == area_low:
                return line_name, idx, st
    return None


def find_best_routes(origin: str, destination: str, mode: str = "all"):
    """Compute Pune Metro and PMPML Bus route options between two Pune areas."""
    origin = (origin or "").strip()
    destination = (destination or "").strip()
    if not origin or not destination:
        return {"routes": [], "summary": "Select both origin and destination areas."}
    if origin.lower() == destination.lower():
        c = AREA_COORDS.get(origin, (18.5204, 73.8567))
        return {
            "routes": [{
                "mode": "Walk / Auto",
                "title": f"Local travel within {origin}",
                "steps": [f"You are already in {origin}. Short auto or walking distance (5-10 mins)."],
                "fare": "Rs 0 - 25",
                "duration_min": 10,
                "frequency": "Anytime",
                "coords": [[c[0], c[1]]],
            }],
            "summary": f"Origin and destination are both in {origin}.",
        }

    routes = []

    # 1. Check direct or 1-interchange Pune Metro route
    if mode in ("all", "metro"):
        orig_matches = []
        dest_matches = []
        for line_name, stations in METRO_LINES.items():
            for idx, st in enumerate(stations):
                if st["area"].lower() == origin.lower() or origin.lower() in st["name"].lower():
                    orig_matches.append((line_name, idx, st))
                if st["area"].lower() == destination.lower() or destination.lower() in st["name"].lower():
                    dest_matches.append((line_name, idx, st))

        same_line_found = False
        for o_line, o_idx, o_st in orig_matches:
            for d_line, d_idx, d_st in dest_matches:
                if o_line == d_line:
                    same_line_found = True
                    stations = METRO_LINES[o_line]
                    step_slice = stations[o_idx:d_idx + 1] if o_idx <= d_idx else list(reversed(stations[d_idx:o_idx + 1]))
                    stops_count = max(1, len(step_slice) - 1)
                    fare = min(35, 10 + stops_count * 3)
                    duration = max(6, stops_count * 3)
                    routes.append({
                        "mode": "Pune Metro",
                        "badge": o_line,
                        "title": f"{o_line}: {o_st['name']} -> {d_st['name']}",
                        "steps": [
                            f"Board {o_line} at {o_st['name']} Metro Station ({origin})",
                            f"Travel {stops_count} stop(s): " + " -> ".join(s["name"] for s in step_slice),
                            f"Exit at {d_st['name']} Metro Station ({destination})",
                        ],
                        "fare": f"Rs {fare}",
                        "duration_min": duration,
                        "frequency": "Every 7-10 mins (6 AM - 10 PM)",
                        "coords": [[s["lat"], s["lng"]] for s in step_slice],
                    })
                    break
            if same_line_found:
                break

        if not same_line_found and orig_matches and dest_matches:
            o_line, o_idx, o_st = orig_matches[0]
            d_line, d_idx, d_st = dest_matches[0]
            o_stations = METRO_LINES[o_line]
            d_stations = METRO_LINES[d_line]
            o_cc = next(i for i, s in enumerate(o_stations) if s["name"] == "Civil Court")
            d_cc = next(i for i, s in enumerate(d_stations) if s["name"] == "Civil Court")
            leg1 = o_stations[o_idx:o_cc + 1] if o_idx <= o_cc else list(reversed(o_stations[o_cc:o_idx + 1]))
            leg2 = d_stations[d_cc:d_idx + 1] if d_cc <= d_idx else list(reversed(d_stations[d_idx:d_cc + 1]))
            stops_count = max(1, (len(leg1) - 1) + (len(leg2) - 1))
            fare = min(35, 10 + stops_count * 3)
            duration = max(12, stops_count * 3 + 5)
            all_coords = [[s["lat"], s["lng"]] for s in leg1] + [[s["lat"], s["lng"]] for s in leg2[1:]]
            routes.append({
                "mode": "Pune Metro (1 Interchange)",
                "badge": f"{o_line} + {d_line}",
                "title": f"{o_st['name']} -> Civil Court -> {d_st['name']}",
                "steps": [
                    f"Board {o_line} at {o_st['name']} ({origin})",
                    "Change lines at Civil Court Interchange Station",
                    f"Board {d_line} towards {d_st['name']} ({destination})",
                ],
                "fare": f"Rs {fare}",
                "duration_min": duration,
                "frequency": "Every 7-10 mins (6 AM - 10 PM)",
                "coords": all_coords,
            })

    # 2. Check PMPML City Bus routes
    if mode in ("all", "bus"):
        for bus in BUS_ROUTES:
            low_areas = [a.lower() for a in bus["areas"]]
            if origin.lower() in low_areas and destination.lower() in low_areas:
                o_pos = low_areas.index(origin.lower())
                d_pos = low_areas.index(destination.lower())
                sub = bus["areas"][o_pos:d_pos + 1] if o_pos <= d_pos else list(reversed(bus["areas"][d_pos:o_pos + 1]))
                coords = [list(AREA_COORDS[a]) for a in sub if a in AREA_COORDS]
                routes.append({
                    "mode": "PMPML City Bus",
                    "badge": f"Bus {bus['route_no']}",
                    "title": f"Bus {bus['route_no']}: {origin} -> {destination}",
                    "steps": [
                        f"Board PMPML Bus {bus['route_no']} ({bus['name']}) from {origin}",
                        "Via: " + " -> ".join(sub),
                        f"Get down at {destination}. Tip: {bus['notes']}",
                    ],
                    "fare": bus["fare"],
                    "duration_min": max(15, int(bus["duration_min"] * (len(sub) / max(2, len(bus["areas"]))))),
                    "frequency": bus["frequency"],
                    "coords": coords,
                })

    # 3. Combined Metro + Feeder / Bus fallback if no direct route
    if not routes:
        o_c = AREA_COORDS.get(origin, (18.5204, 73.8567))
        hub_c = AREA_COORDS.get("Shivajinagar", (18.5308, 73.8475))
        d_c = AREA_COORDS.get(destination, (18.5204, 73.8567))
        routes.append({
            "mode": "Metro + PMPML Bus Combo",
            "badge": "Best Connected",
            "title": f"{origin} -> Shivajinagar / Swargate Hub -> {destination}",
            "steps": [
                f"Take a PMPML bus or Aqua/Purple Metro from {origin} to Shivajinagar Civil Court / Swargate Hub",
                f"Transfer to PMPML City Bus or Metro Feeder towards {destination}",
                "Tip: Use PMPML Daily Pass (Rs 50/day) or Pune Metro MahaCard for 10% off.",
            ],
            "fare": "Rs 30 - 50",
            "duration_min": 45,
            "frequency": "Every 10-15 mins",
            "coords": [[o_c[0], o_c[1]], [hub_c[0], hub_c[1]], [d_c[0], d_c[1]]],
        })

    routes.sort(key=lambda r: r["duration_min"])
    return {
        "routes": routes,
        "summary": f"Found {len(routes)} transit option(s) from {origin} to {destination}.",
    }
