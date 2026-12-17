# SettleIn Web App

A full-stack Flask + SQLite web application helping bachelors relocating to a new city (Pune) find PGs, flats, mess/tiffin services, Pune Metro & PMPML City Bus routes, essentials, and nearby places on OpenStreetMap—along with a complete Owner Dashboard to list properties/mess and manage enquiries.

## How to Run

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Start the Flask server from the `settlein` folder:
   ```bash
   python app.py
   ```
3. Open `http://127.0.0.1:5000` in your browser.

## Features

- **Role-Based Registration & Login (`login.html`)**:
  - **Bachelor Registration** -> verifies College/Aadhaar ID document (real file signature + image validation via Pillow) + 6-digit server-side OTP -> opens `home.html`.
  - **Owner Registration** -> verifies Property/PG/Flat/Mess documents + 6-digit OTP -> auto-creates initial PG/Mess listing(s) -> opens `owner.html`.
  - Supports both **Password Login** and **OTP Login**.
  - Optional SMTP email OTP via environment variables `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` (otherwise shows a local preview OTP on screen and in server logs).
- **Bachelor Portal (`home.html`, `pg.html`, `mess.html`, `travel.html`, `essentials.html`, `places.html`, `services.html`, `saved.html`)**:
  - Area & budget filters, Favorites/Saved, Enquiries (`My Enquiries` tracking), Reviews & Ratings.
  - **Pune Metro & PMPML Bus Route Finder (`travel.html`)**: Purple & Aqua Line routes with Civil Court interchange + PMPML bus corridors plotted on **OpenStreetMap (Leaflet)**.
  - **OpenStreetMap Location Explorer (`places.html` & Map Modals)**: Interactive OpenStreetMap pins, geolocation ("My Location"), and OpenStreetMap directions links (no API key needed).
  - **SettleIn Assistant Chatbot**: Answers PG/Mess/budget queries and Metro/Bus route questions with interactive OpenMap & Enquire links.
- **Owner Dashboard (`owner.html`)**:
  - Manage PG, Mess, Flat & Service listings with an interactive OpenStreetMap pin picker.
  - View & reply to Bachelor enquiries, track views/favorites/reviews, view & upload verified documents, and update owner profile.
  - Demo owner account: `owner@settlein.com` / `Owner@123`.
