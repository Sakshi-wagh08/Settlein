# SettleIn Web App (Upgraded)

A full-stack Flask + SQLite web application helping bachelors relocating to Pune, Maharashtra find PGs, flats, mess/tiffin services, Pune Metro & PMPML City Bus routes, essentials, and nearby places on OpenStreetMap—with an Owner Dashboard, Admin Verification Portal, and AES-256-GCM Encrypted Document Management.

## Installation & Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and configure `SETTLEIN_SECRET` and `SETTLEIN_ENC_KEY` (optional in dev; auto-generated outside DB/source if omitted).
3. Bootstrap the first Administrator account (no public admin registration exists):
   ```bash
   flask --app app create-admin
   ```
4. Start the Flask server from the `settlein` folder:
   ```bash
   python app.py
   ```
5. Open `http://127.0.0.1:5000` in your browser.

## Key Upgraded Features

- **Interactive Map & Route Finder (`travel.html`, `routes_map.py`, `mapping.py`)**:
  - Click anywhere on the OpenStreetMap (Leaflet) to place draggable Origin and Destination markers with automatic reverse geocoding.
  - Nominatim address & landmark autocomplete with local SQLite `geocoding_cache` and rate limiting.
  - OSRM road routing (walking, driving, cycling) alongside stored Pune Metro (Purple & Aqua Lines) and PMPML bus corridors, clearly labeled by route source.
- **Secure Encrypted Document Management (`documents.html`, `routes_docs.py`, `security.py`)**:
  - Private storage outside `static/` with cryptographically random filenames and AES-256-GCM encryption at rest.
  - Magic-byte signature validation, executable rejection, Pillow integrity checks, EXIF/GPS stripping for public display images, SHA-256 checksums, and access audit logs.
- **Admin Verification Portal (`admin.html`, `routes_admin.py`)**:
  - Role-based access control (`bachelor`, `owner`, `admin`) enforced on backend APIs.
  - Manual owner verification workflow (`pending`, `under_review`, `verified`, `rejected`, `suspended`) with document preview, rejection reasons, suspension confirmation, and `admin_audit_logs`.
- **Normalized Relational Database (`db.py`)**:
  - Automatic pre-migration backup (`backups/`), normalized tables for users, profiles, owner verification, listings, locations, transit, and encrypted files, preserving all existing records.

## Automated Testing

Run the `pytest` suite with coverage:
```bash
python -m pytest settlein/tests --cov=settlein --cov-report=term-missing -v
```
