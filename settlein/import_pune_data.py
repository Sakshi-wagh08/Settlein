"""Extensible Pune Rooms, Hostels, PGs & Mess Data Importer."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import get_config
from db import get_connection, init_schema, now_iso

CURATED_PUNE_HOSTELS_AND_ROOMS = [
    ("pg", "MIT WPU Student Residency", "Kothrud", 8500, "month", 4.4, "2/3 sharing, WiFi, Study table, Near MIT WPU", 18.5177, 73.8151, "Paud Road, Kothrud, Pune 411038", "WiFi,Study Table,CCTV,Water Purifier", "Double / Triple", "curated_pune"),
    ("pg", "Karve Road Boys Hostel", "Kothrud", 7200, "month", 4.2, "Walking distance to Karve Statue & Metro", 18.5074, 73.8077, "Karve Road, Kothrud, Pune 411038", "WiFi,Laundry,Power Backup", "Triple", "curated_pune"),
    ("flat", "1BHK Bachelor Flat - Vanaz", "Kothrud", 15000, "month", 4.5, "Semi-furnished 1BHK near Vanaz Metro Station", 18.5089, 73.7924, "Near Vanaz Metro, Kothrud, Pune 411038", "Parking,Water 24x7,Balcony", "1BHK", "curated_pune"),
    ("pg", "Symbiosis Viman Nagar PG", "Viman Nagar", 10500, "month", 4.6, "AC/Non-AC rooms near Phoenix Marketcity", 18.5679, 73.9143, "Datta Mandir Chowk, Viman Nagar, Pune 411014", "WiFi,AC,Housekeeping,Security", "Single / Double", "curated_pune"),
    ("pg", "Hinjewadi Phase 1 IT Hostel", "Hinjewadi", 8000, "month", 4.3, "Close to Rajiv Gandhi Infotech Park Phase 1", 18.5913, 73.7389, "Phase 1, Hinjewadi, Pune 411057", "WiFi,Meals,Shuttle,Parking", "Double", "curated_pune"),
    ("pg", "Wakad Youth Co-Living", "Wakad", 9000, "month", 4.4, "Fully furnished rooms near Bhumkar Chowk", 18.5987, 73.7618, "Bhumkar Chowk, Wakad, Pune 411057", "WiFi,Gym,Laundry,Power Backup", "Double", "curated_pune"),
    ("pg", "Baner High Street Stays", "Baner", 9500, "month", 4.5, "Modern bachelor PG near Balewadi High Street", 18.5590, 73.7868, "Baner Road, Pune 411045", "WiFi,AC,Kitchen Access,Security", "Single / Double", "curated_pune"),
    ("mess", "Annapurna Home Tiffin", "Kothrud", 3200, "month", 4.5, "Pure Veg Maharashtrian thali, lunch & dinner", 18.5095, 73.8120, "Dahanukar Colony, Kothrud, Pune 411038", "Pure Veg,Tiffin Delivery", "Veg", "curated_pune"),
    ("mess", "Deccan Gymkhana Student Mess", "Deccan", 3500, "month", 4.3, "Unlimited hygienic meals near Fergusson College", 18.5167, 73.8415, "FC Road, Deccan Gymkhana, Pune 411004", "Veg / Non-Veg,Monthly Pass", "Both", "curated_pune"),
    ("pg", "Kharadi EON IT Park PG", "Kharadi", 8800, "month", 4.3, "5 mins from EON IT Park & World Trade Center", 18.5515, 73.9495, "EON Free Zone Road, Kharadi, Pune 411014", "WiFi,Meals,Laundry,CCTV", "Double / Triple", "curated_pune"),
]


def import_curated_records(db_path: str) -> int:
    conn = get_connection(db_path)
    init_schema(conn)
    inserted = 0
    for item in CURATED_PUNE_HOSTELS_AND_ROOMS:
        cat, name, area, price, unit, rating, info, lat, lng, address, amenities, sharing_type, source = item
        exists = conn.execute(
            "SELECT id FROM listings WHERE name=? AND area=?", (name, area)
        ).fetchone()
        if exists:
            continue
        cur = conn.execute(
            """INSERT INTO listings(cat, name, area, price, unit, rating, info, lat, lng, address, amenities, sharing_type, status, data_source, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
            (cat, name, area, price, unit, rating, info, lat, lng, address, amenities, sharing_type, source, now_iso()),
        )
        lid = cur.lastrowid
        conn.execute(
            """INSERT OR IGNORE INTO listing_locations(listing_id, formatted_address, suburb, lat, lng, geocoding_source)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (lid, address, area, lat, lng, source),
        )
        conn.execute("INSERT OR IGNORE INTO listing_pricing(listing_id, monthly_rent) VALUES (?, ?)", (lid, price))
        conn.execute("INSERT OR IGNORE INTO listing_availability(listing_id, is_available) VALUES (?, 1)", (lid,))
        inserted += 1
    conn.commit()
    conn.close()
    return inserted


if __name__ == "__main__":
    cfg = get_config()
    count = import_curated_records(cfg.DB_PATH)
    print(f"Imported {count} new Pune room/hostel/mess records into {cfg.DB_PATH}.")
