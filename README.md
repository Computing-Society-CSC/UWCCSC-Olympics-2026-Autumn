# UWC CSC Winter Olympics 2026 - Tournament Management System

## 📋 Project Overview

UWC CSC Winter Olympics 2026 is a dedicated tournament management system designed for the annual sports festival at UWC Changshu China. This is the **third generation** of the system, built upon the successful operation of the previous two years with comprehensive optimizations and enhanced features. The system supports complete knockout tournament management, real-time score updates, and automatic point calculation.

## 🏗️ System Architecture

- **Backend Framework**: Flask (Python) with Flask-SQLAlchemy
- **Database**: MySQL (via PyMySQL)
- **Frontend**: HTML/CSS/html/JavaScript (Responsive Design)
- **Deployment**: Local execution, LAN access, Public access via tunneling

Project files are grouped by purpose: Python modules in `backend/`, page templates in
`frontend/`, static files in `assets/`, sports rulebooks in `RuleBook/` (2026 edition; older
editions are archived under `RuleBook/archive/`), and the MySQL
schema in `database/schema_mysql.sql`.

## ✨ Core Features

### 1. Event Management

- Create/Edit/Delete tournament events
- Multi-round knockout tournament support:
  - **Round 1**: Quarter Finals (6 matches)
  - **Round 2**: Semi Finals (3 matches)
  - **Round 3**: Round Robin Finals (3 matches)
- Automatic bracket generation

### 1b. Sport Formats (2026 Rulebook)

- **Track & Field**: 60m, 125m, 400m, 800m, 4×100m relay, long jump
  - Since 2026-11-16 every track & field event is split into Male (10 participants) and Female (14 participants); B3 Baile and C5 Efie do not enter male events.
  - 60m / 200m / 400m / 4×100m use heats + finals; 800m is a single race without finals. Heats are entered manually: male 2×5, female 5/5/5; finals use 6 lanes seeded 5/3/1/2/4/6 by qualifying place.
- **Swimming**: 50m freestyle, 50m breaststroke, and the 4×50m mixed relay
  - Individual swimming is split into Male (10) and Female (14) events; the relay stays Mixed (12 house teams).
- **Football**: 12 houses → 6 → 3 → 3-house round robin · 7v7 · 15 minutes; knockout ties go to penalties; Round 3 uses win 3 / draw 1 / loss 0
- **Food Eating**: three challenge rounds, 12–1 points per round, cumulative final ranking
- **Speed Chess**: 3 boards per fixture; win 1, draw 0.5; a 1.5–1.5 fixture goes to a head-to-head tiebreak
- **Category**: Individual / Team / House is auto-selected from the sport and can still be overridden
- **Gender**: each event can be tagged Male / Female / Mixed. Individual events are single-gender after the 2026-11-08 update. Create separate Male and Female events for split draws; this also drives the B3/C5 placement bonus on individual men's events. Since 2026-11-14 Team events no longer receive that bonus; House events still do.

### 1c. Mixed vs All-Girls House Rules (2026-11-08)

Source: [`RuleBook/2026 Rule Updates - Mixed vs All-Girls.docx`](RuleBook/2026%20Rule%20Updates%20-%20Mixed%20vs%20All-Girls.docx). These rules apply when a mixed house plays an all-girls house (**B3 Baile, C5 Efie**). The site shows the rules and marks the all-girls side; **scores are entered manually after applying any doubling** — the site does not recalculate them. Implementation notes and the manual scoring table are in [`info/Rule_Update_2026-11-08.md`](info/Rule_Update_2026-11-08.md).

- **Team-event sign-up**: participants from all-girls houses may enter at most two team events. This is managed offline; the site has no roster module.
- **Football** (R1–R3): a mixed house may field at most 2 male players, one of them the goalkeeper; 3 substitutes (1 male, 2 female); the male:female ratio is fixed once the match starts. If the mixed house fields an all-female lineup, normal rules apply. Otherwise the all-girls house defends a smaller goal and its goals count double.
- **Basketball**: the all-girls house chooses a size 6 or 7 ball; a mixed house may have at most 1 male player on the court, and he may not score from inside the key; female players' points count double on both teams. Manual formula: `final = team total + female points`.
- **Volleyball**: a mixed house may have at most 2 male players in the event; male players must control their spike force; the referee may remove players.
- **Frisbee**: a mixed house may have at most 2 male players on the field; when playing an all-girls house, the all-girls house's points count double.
- **House events** (dodgeball, tug of war): at most one faculty member may participate and occupies one player slot; all-girls houses may field three additional players.
- **Individual events**: no mixed male/female fields. A female participant registered for a male event competes as an additional participant in the corresponding female event. The site only warns in the event form; it does not block or move entries.

2026 event scoring categories:

| Category | Sports |
| --- | --- |
| Individual | Track and Field, Swimming, Tennis, Badminton, Long Jump, Table Tennis, Food Eating, Arm Wrestling, Darts, Kayaking |
| Team | Archery, Track and Field Relay, Swimming Relay, Basketball, Volleyball, Football, Frisbee, Speed Chess |
| House | Tug of War, Dodgeball |

### 2. Scoring System

- Real-time score upload
- Automatic winner determination and advancement
- Tie prevention validation
- Live winner display

### 3. Points System (**3rd Generation Improvement**)

- **Competition Points**: Automatically calculated based on rankings
  - Individual: 25/20/15
  - Team: 50/45/40
  - House: 75/65/55
- **Participation Points**: Manually adjustable (New in 3rd Gen)
- **Total Points** = Competition Points + Participation Points
- **Anti-tampering**: Points automatically deducted when matches are deleted

### 4. House Points Breakdown

- View each house's competition and participation points
- See which event results contribute to each house's total
- Access the breakdown from the home page and site navigation
- Final-day results hiding mechanism

### 5. Time Control (**3rd Generation Improvement**)

- Automatic match status updates (scheduled tasks)
- Configurable final-day results release time
- Automatic ranking hiding before release

### 6. Admin Dashboard

- Key-protected access
- House points management
- Player management (optional)
- Release time configuration

## 🚀 Improvements from Previous Generations

### First Generation (2024)

- SQLite database
- Basic knockout tournament
- Manual point management

### Second Generation (2025)

- Migrated to MongoDB
- Introduced automatic advancement
- Basic point calculation

### Third Generation (2026) - **Current Version**

- ✅ **Dual Points System**: Competition + Participation points
- ✅ **Anti-tampering**: Automatic point deduction on match deletion
- ✅ **Automatic Time Control**: Scheduled match status updates
- ✅ **Round Robin Finals**: Each finalist plays every other
- ✅ **Live Winner Display**: Instant winner determination
- ✅ **LAN Access**: Direct access within campus network
- ✅ **Mobile Optimization**: Responsive design for phones

## 📦 Installation & Deployment

### Requirements

- Python 3.8+
- MySQL 8.0+ server
- pip package manager

### First-Time Setup

1. **Clone the repository**

```bash
git clone https://github.com/Computing-Society-CSC/UWCCSC-Olympics-2026-Autumn.git
cd UWCCSC-Olympics-2026-Autumn
```

## ⚙️ Configuration (.env)

All secrets and environment-specific settings are stored in `.env`, which is **git-ignored** and read by [`backend/config.py`](backend/config.py:1). Do not commit or share this file.

A safe template is included as [`.env.example`](.env.example): copy it to `.env` and fill in the real values.

Before deployment, replace the placeholder `SECRET_KEY` in `.env` with a strong private value.

| Variable | Description | Current local setting |
| --- | --- | --- |
| `SECRET_KEY` | Management key; access the dashboard at `http://<host>/<key>/management/` | Set in `.env`; do not share it |
| `HOST` | Listening address; `0.0.0.0` allows LAN access | `0.0.0.0` |
| `PORT` | Listening port; unset locally, so the default `80` is used. Docker sets it to `5000` | unset |
| `DEBUG` | Debug mode; use `false` for live competition deployments | `true` (change before deployment) |
| `SQL_HOST` / `SQL_PORT` | MySQL host and port | `localhost` / `3306` |
| `SQL_USER` / `SQL_PASSWORD` | MySQL username and password | `root` / empty |
| `SQL_DATABASE` / `SQL_CHARSET` | Database name and character set | `olympics2026` / `utf8mb4` |
| `DATABASE_URL` | Full connection string; overrides the `SQL_*` settings above | unset |

The six competition dates, the opening time used by the home-page countdown, and the final-day
release time are **not** configured in `.env`. They are stored in the database `settings` table and
edited at `http://<host>/<key>/management/release-time/` (Day 1 + opening time + release time;
Day 2–6 are derived).

### Every Time You Run the Website

1. Start MySQL locally (or use the Docker setup). Make sure the database in `.env` exists.
2. Test the connection:

```bash
python Testconnection.py
```

3. Start the server:

```bash
python run.py
```

Continue to the last command only after the connection test prints `MySQL connection successful.` Keep the terminal window open while the website is running.

- Website: `http://127.0.0.1/`
- LAN address: printed by `run.py` when the server starts
- Management dashboard: printed by `run.py`; the URL contains the secret management key
- Stop the website: press `Control+C` in the terminal running `run.py`
- If startup reports that port 80 is already in use, another copy of the website is probably already running. Stop it with `Control+C` before starting again.

Notes:

- Values in `.env` override same-named system variables, preventing unrelated globals such as `DEBUG=release` from taking effect.
- The current `.env` uses `DEBUG=true` for development; set it to `false` before live competition deployment, then restart `run.py` manually.
- `DATABASE_URL`, when enabled, overrides all separate `SQL_*` settings.
- Changing `SECRET_KEY` changes the management URL to `/<new-key>/management/`; old links return to the home page.
- For containers, pass settings with `--env-file` and do not include `.env` in the image.
