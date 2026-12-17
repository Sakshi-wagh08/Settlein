# SettleIn Web App

A full-stack Flask + SQLite web application helping bachelors and relocating users in Pune discover PGs, flats, mess/tiffin services, Pune Metro & PMPML City Bus routes, essentials, and nearby places on OpenStreetMap—with role-based portals for **Users**, **Owners**, and **Administrators**.

## Key Features

- **Three Role-Based Portals (`login.html`)**:
  - **User (`home.html`, `pg.html`, `mess.html`, `travel.html`, `essentials.html`, `places.html`, `services.html`, `saved.html`, `profile.html`)**: Browse, search, filter, sort, save, view OpenStreetMap pins & transit routes, and manage profile/document verification. Direct owner enquiries are unlocked once email and identity documents are verified and approved by an admin.
  - **Owner (`owner.html`)**: Manage PG/Mess/Flat/Service listings, images, pricing, availability, OpenStreetMap locations, verification documents, and respond to enquiries from verified users.
  - **Admin (`admin.html`)**: Review and approve/reject identity verification submissions with reasons, monitor listings, resolve reported listings, and manage user/owner accounts.
- **Email OTP Verification & Password Reset**: Real SMTP delivery via Python `smtplib` with hashed, time-limited OTPs, attempt limits, and resend rate limiting.
- **Profile Document Verification**: Moved out of registration onto `profile.html` with magic-byte & Pillow validation, private authenticated viewing, status tracking (`Not Submitted`, `Pending Review`, `Approved`, `Rejected`), and resubmission on rejection.

## Setup & Running

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Configure environment variables (copy `.env.example` to `.env` and fill in your SMTP and secret key settings):
   ```bash
   cp .env.example .env
   ```
3. Provision the first Admin account securely via CLI:
   ```bash
   python create_admin.py --email admin@settlein.com --name "Platform Admin"
   ```
4. Start the Flask server:
   ```bash
   python app.py
   ```
5. Open `http://127.0.0.1:5000` in your browser.
