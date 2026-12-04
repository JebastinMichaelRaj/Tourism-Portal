# Wanderlust Tours – Tourism Management Portal

A full-stack Django 5 web application for selling tour packages online: customers browse and book
trips, leave reviews, and manage their profile, while administrators manage inventory, bookings,
customers and review moderation from a role-based portal and a customised Django admin.

## Features

| Module | Highlights |
|---|---|
| **Tour packages** | Create / list / view / edit / delete packages (title, destination, description, duration, price, seats, dates, image). Search by keyword, filter by destination, price range and departure dates, sort, paginate (9 per page). |
| **Bookings** | Customers book *N* travelers. Seats are checked and decremented atomically; statuses `pending → confirmed` and `cancelled`; cancelling restores the seats. Admins confirm / cancel from a management list. |
| **Customers** | Registration, login/logout, profile + password change. Admins list, search, view booking history and (de)activate customers. |
| **Feedback** | Customers rate (1–5) and review packages they have booked (one review per package). Reviews start *pending*; admins approve / reject / delete. Only approved reviews are public and counted in averages. |
| **Advanced** | Role-based access (admin vs customer), validation everywhere, pagination, custom 400/403/404/500 pages, customised Django admin, admin statistics dashboard (bookings, revenue, occupancy, 6-month trend, top packages) and a customer dashboard. |

## Technology stack

* Python 3.10–3.12, Django 5.0, SQLite, Pillow (image uploads)
* Django templates + Bootstrap 5.3 (loaded from the jsDelivr CDN, so the browser needs internet access)
* Django's built-in auth, ORM, class-based views, messages framework, `unittest`-style `TestCase`s

## Architecture

```
tourism_portal/   project: settings (env-driven), root URLs, WSGI/ASGI
core/             home page, dashboards, shared mixins/forms/template tags, seed command, error pages helpers
accounts/         Profile model, registration/login/profile views, admin-side customer management
packages/         TourPackage model (+ queryset helpers), CRUD + search/filter views
bookings/         Booking model, services.py (ALL seat inventory logic), views, admin actions
feedback/         Review model, review + moderation views
templates/        base layout, partials (pagination, form fields), 400/403/404/500
```

Design notes:

* **Roles** – *admin* = `is_staff`, *customer* = authenticated non-staff user. `AdminRequiredMixin` /
  `CustomerRequiredMixin` (`core/mixins.py`) redirect anonymous users to login and return **403** to
  the wrong role. Customers can only see their own bookings (others return 404).
* **Seat integrity** – `bookings/services.py` is the only code that changes `available_seats`. It uses
  a conditional atomic `UPDATE … available_seats = available_seats - n WHERE available_seats >= n`
  inside a transaction, so overselling is impossible even under concurrency. DB `CHECK` constraints
  also guarantee `available_seats <= total_seats`, `end_date >= start_date`, `travelers >= 1`,
  `rating BETWEEN 1 AND 5`, and one review per user/package.
* **Packages with bookings cannot be deleted** (`on_delete=PROTECT`); deactivate them instead.
* Editing `total_seats` keeps already-booked seats intact (`available = total − booked`).
* The Django admin deliberately manages bookings through *actions* (confirm / cancel) so seat counts
  can never drift.

## Installation

```bash
# 1. unzip and enter the project
unzip tourism_portal.zip && cd tourism-portal

# 2. virtual environment
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

# 3. dependencies
pip install -r requirements.txt

# 4. configuration (secrets come from the environment, never from code)
cp .env.example .env                 # then edit .env
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
#   -> paste the output as DJANGO_SECRET_KEY in .env, keep DJANGO_DEBUG=True for local development

# 5. database
python manage.py migrate

# 6. sample data (admin, 8 customers, 13 packages with generated images, bookings, reviews)
python manage.py seed_data            # add --flush to reseed, --no-images to skip images

# 7. run
python manage.py runserver            # http://127.0.0.1:8000/
```

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | – | Required unless `DJANGO_DEBUG=True` (a throw-away key is generated) or tests run |
| `DJANGO_DEBUG` | `False` | Enables debug, and media/static serving by `runserver` |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma separated |
| `DJANGO_DB_PATH` | `./db.sqlite3` | SQLite file location |
| `DJANGO_CURRENCY_SYMBOL` | `$` | Currency shown in pages |
| `DJANGO_SECURE_COOKIES` | `False` | Set `True` behind HTTPS (only applies when debug is off) |

## Default logins (after `seed_data`)

| Role | Username | Password |
|---|---|---|
| Administrator | `admin` | `Admin@12345` |
| Customers | `aarav`, `priya`, `liam`, `sofia`, `kenji`, `emma`, `omar`, `chloe` | `Customer@123` |

**Change these immediately outside local development.** To create your own administrator instead:
`python manage.py createsuperuser`. Superusers/staff get the admin role automatically.
The Django admin lives at `/admin/`.

## Running the tests

```bash
python manage.py test            # whole suite
python manage.py test bookings   # seat logic, cancellation and permission tests only
python manage.py makemigrations --check --dry-run   # confirms migrations match the models
```

The suite covers: seat decrement / overbooking / exact-capacity / sold-out, cancellation restoring seats
(and not twice), cancellation rules after departure, status transitions, role-based access for every
module (anonymous → login, wrong role → 403, other customer's data → 404), package CRUD and form
validation, search/filter/sort/pagination, review eligibility and moderation, registration/profile,
admin customer management, dashboard statistics, custom error pages and the seed command.

## Modules and URLs

| Module | URL | Access | Description |
|---|---|---|---|
| Core | `/` | public | Home: hero search, stats, departing-soon packages |
| | `/dashboard/` | customer (admins are redirected) | Customer dashboard |
| | `/manage/dashboard/` | admin | Statistics dashboard |
| Accounts | `/accounts/register/` `/login/` `/logout/` (POST) | public / any | Authentication |
| | `/accounts/profile/` `/password/` | logged in | Profile & password change |
| | `/accounts/customers/` | admin | Search/filter customer list |
| | `/accounts/customers/<id>/` | admin | Customer detail + booking history |
| | `/accounts/customers/<id>/toggle-active/` (POST) | admin | Activate / deactivate |
| Packages | `/packages/` | public | List with search, filters, sort, pagination |
| | `/packages/<id>/` | public (inactive: admin) | Detail + reviews |
| | `/packages/new/` `/<id>/edit/` `/<id>/delete/` | admin | CRUD |
| Bookings | `/bookings/book/<package_id>/` | customer | Booking form |
| | `/bookings/` | customer | My bookings (status filter) |
| | `/bookings/<id>/` | owner or admin | Booking detail |
| | `/bookings/<id>/cancel/` (POST) | owner or admin | Cancel & restore seats |
| | `/bookings/<id>/confirm/` (POST) | admin | Confirm pending booking |
| | `/bookings/manage/` | admin | All bookings (search + status filter) |
| Feedback | `/reviews/package/<package_id>/new/` | customer who booked | Write review |
| | `/reviews/<id>/edit/` `/<id>/delete/` | owner (delete: also admin) | Edit (re-moderated) / delete |
| | `/reviews/moderation/` | admin | Queue with approve / reject / pending |
| | `/reviews/<id>/moderate/` (POST) | admin | Moderation action |

### Django admin customisation (`/admin/`)

* **Users** – profile inline, booking-count column, filters and search.
* **Tour packages** – seats column, image thumbnail, date hierarchy, inline activation, bulk activate/deactivate; seat inventory is read-only and derived.
* **Bookings** – read-only; bulk *Confirm* and *Cancel (restores seats)* actions; no add/delete.
* **Reviews** – inline status editing, bulk approve/reject.

## Sample output

> Figures below illustrate the seeded data. Seeding is deterministic in structure, but dates are
> relative to the day you run it and exact counts/revenue depend on that run.

**Home (`/`)** – A blue-teal hero with a search bar (destination + departure date). Below it, four
stat tiles (e.g. *12 upcoming tours · 8 happy travelers · 4.2 average rating · 14 reviews*), a row of
popular-destination chips (e.g. *Kerala, India (1)*), and a grid of up to six "Departing soon" cards such as
**Dubai Desert Safari – Dubai, UAE – $980.00 – 24 seats left**, each with image, date, duration and star rating.

**Package list (`/packages/`)** – A filter panel (keyword, destination, min/max price, departing
from/until, sort, "seats left") above a 3-column card grid, 9 per page with numbered pagination. Example:
`?destination=bali&max_price=1500` shows **Bali Wellness Getaway – $1,150.00 – 7 days**. Invalid
ranges (min > max) show an inline error and the filter is ignored.

**Package detail (`/packages/<id>/`)** – Large image, destination, average rating, description, and
approved reviews (e.g. *★★★★★ "Absolutely unforgettable" – Priya Nair*). A sticky side card shows
**$850.00 per traveler**, dates *21 Dec → 26 Dec*, "17 of 20 seats left", an occupancy bar and a **Book now** button
(admins see *Edit/Delete* instead; sold-out tours show a disabled "Sold out" button). Customers with a booking see **Write a review**.

**Booking form (`/bookings/book/<id>/`)** – Travelers input (limited to remaining seats) and optional special
requests, next to a summary card with live estimated total (e.g. 3 × $850.00 = **$2,550.00**). Submitting
more travelers than seats shows *"Only 3 seat(s) are available for this tour."*; success redirects to the
booking page: *"Booking BK-00042 received for 3 traveler(s). It is pending confirmation."*

**Customer dashboard (`/dashboard/`)** – Greeting plus tiles (*Total bookings 4 · Active 3 · Confirmed spend
$3,200.00 · Reviews 2*), "Upcoming trips" list with status badges, "Recent bookings" table, a
"Share your experience" list of booked-but-unreviewed packages, and "My reviews" with moderation status.

**Admin dashboard (`/manage/dashboard/`)** – Eight tiles (confirmed revenue, pending revenue, total bookings, seat
occupancy %, active packages, customers, pending and cancelled bookings), a 6-month revenue bar chart with
booking counts per month, a "Top packages" table (bookings and revenue), and the latest bookings with links
to customers. Shortcuts: *New package* and *Moderate reviews* (with pending-count badge).

## Troubleshooting

* `ImproperlyConfigured: Set the DJANGO_SECRET_KEY…` – create `.env` (step 4) or export the variable.
* Images/CSS missing with `DJANGO_DEBUG=False` – `runserver` only serves static/media in debug; use a real web server in production (`collectstatic`).
* Unstyled pages – Bootstrap loads from a CDN; check your internet connection.
