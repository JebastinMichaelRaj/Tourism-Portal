"""Load demo data: an admin, customers, tour packages, bookings and reviews.

    python manage.py seed_data            # only seeds an empty database
    python manage.py seed_data --flush    # wipes packages/bookings/reviews + demo customers first
    python manage.py seed_data --no-images
"""
import random
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from bookings.models import Booking
from bookings.services import cancel_booking, confirm_booking, create_booking
from feedback.models import Review
from packages.models import TourPackage

User = get_user_model()

ADMIN = {"username": "admin", "email": "admin@example.com", "password": "Admin@12345"}
CUSTOMER_PASSWORD = "Customer@123"

CUSTOMERS = [
    ("aarav", "Aarav", "Sharma", "+91 98400 11111", "Chennai", "India"),
    ("priya", "Priya", "Nair", "+91 98400 22222", "Kochi", "India"),
    ("liam", "Liam", "O'Connor", "+353 85 123 4567", "Dublin", "Ireland"),
    ("sofia", "Sofia", "Martinez", "+34 612 345 678", "Madrid", "Spain"),
    ("kenji", "Kenji", "Tanaka", "+81 90 1234 5678", "Osaka", "Japan"),
    ("emma", "Emma", "Wilson", "+1 415 555 0134", "San Francisco", "USA"),
    ("omar", "Omar", "Haddad", "+971 50 123 4567", "Dubai", "UAE"),
    ("chloe", "Chloe", "Dubois", "+33 6 12 34 56 78", "Lyon", "France"),
]

# (title, destination, description, days, price, seats, start offset in days, active)
PACKAGES = [
    ("Kerala Backwaters Escape", "Kerala, India", "Drift through palm-fringed canals on a private houseboat, taste fresh Malabar cuisine and unwind on the beaches of Kovalam.", 6, "850.00", 20, 21, True),
    ("Santorini Sunset Retreat", "Santorini, Greece", "Whitewashed villages, caldera views and unforgettable sunsets, with a wine tasting and a private catamaran cruise.", 7, "1450.00", 16, 35, True),
    ("Swiss Alps Adventure", "Interlaken, Switzerland", "Scenic rail journeys, alpine hikes and a cable-car ride to Jungfraujoch, based in charming Interlaken.", 8, "2100.00", 12, 50, True),
    ("Bali Wellness Getaway", "Bali, Indonesia", "Daily yoga, rice-terrace walks, temple visits and spa treatments in Ubud and the southern coast.", 7, "1150.00", 18, 28, True),
    ("Kyoto Cultural Journey", "Kyoto, Japan", "Tea ceremonies, shrines and bamboo forests, plus a bullet-train day trip to Nara.", 9, "2350.00", 14, 70, True),
    ("Dubai Desert Safari", "Dubai, UAE", "Dune bashing, a luxury desert camp, the Burj Khalifa and a traditional dhow dinner cruise.", 5, "980.00", 24, 14, True),
    ("Maldives Overwater Escape", "Maldives", "Stay in an overwater villa with snorkelling, sandbank picnics and sunset dolphin cruises.", 6, "2800.00", 10, 90, True),
    ("Machu Picchu Trek", "Cusco, Peru", "A guided four-day Inca Trail hike ending at sunrise over Machu Picchu, with Cusco city tour.", 10, "2600.00", 12, 120, True),
    ("Paris & Provence Classic", "Paris, France", "Museums and cafés in Paris, then lavender fields and markets in Provence by high-speed train.", 8, "1980.00", 16, 60, True),
    ("Iceland Northern Lights", "Reykjavik, Iceland", "Chase the aurora, soak in the Blue Lagoon and explore glaciers and waterfalls on the Golden Circle.", 6, "1750.00", 14, 150, True),
    ("Rajasthan Royal Heritage Tour", "Jaipur, India", "Forts, palaces and bazaars across Jaipur, Jodhpur and Udaipur with a camel ride at dusk.", 7, "900.00", 20, -45, True),
    ("Thailand Island Hopping", "Phuket, Thailand", "Longtail boats, snorkelling in Phi Phi and Krabi beach days, with street-food evenings.", 8, "1050.00", 18, -20, True),
    ("Old Town Walking Tour (Archived)", "Prague, Czechia", "A retired itinerary kept for record purposes.", 3, "300.00", 15, 40, False),
]

REVIEWS = [
    (5, "Absolutely unforgettable", "Everything was perfectly organised and our guide was fantastic. Would book again in a heartbeat."),
    (5, "Worth every penny", "Great accommodation, smooth transfers and the itinerary struck a lovely balance of activity and rest."),
    (4, "Very good trip", "Well planned with friendly staff. A couple of days felt rushed but overall a wonderful experience."),
    (4, "Great value", "Excellent communication before departure and lots of local flavour. Highly recommended."),
    (3, "Decent, with room to improve", "The destination was beautiful but some transfers ran late. Staff handled it politely."),
    (5, "Magical", "A real highlight of our year. The small group size made it feel personal."),
    (2, "Not what I expected", "The hotel was further from the centre than described, though the guide did their best."),
]


def make_image(label, seed):
    """Create a simple gradient JPEG with the destination name (no external assets)."""
    from PIL import Image, ImageDraw

    rng = random.Random(seed)
    top = tuple(rng.randint(30, 200) for _ in range(3))
    bottom = tuple(rng.randint(30, 200) for _ in range(3))
    width, height = 800, 500
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / (height - 1)
        draw.line([(0, y), (width, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    draw.text((32, height - 48), label, fill=(255, 255, 255))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


class Command(BaseCommand):
    help = "Seed the database with sample packages, customers, bookings and reviews."

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true",
                            help="Delete all packages, bookings, reviews and demo customers first.")
        parser.add_argument("--no-images", action="store_true", help="Skip generating package images.")

    @transaction.atomic
    def handle(self, *args, **options):
        rng = random.Random(42)
        today = timezone.localdate()
        now = timezone.now()

        if options["flush"]:
            Review.objects.all().delete()
            Booking.objects.all().delete()
            TourPackage.objects.all().delete()
            User.objects.filter(username__in=[c[0] for c in CUSTOMERS]).delete()
            self.stdout.write("Existing demo data removed.")

        admin, created = User.objects.get_or_create(
            username=ADMIN["username"],
            defaults={"email": ADMIN["email"], "is_staff": True, "is_superuser": True,
                      "first_name": "Portal", "last_name": "Admin"},
        )
        if created:
            admin.set_password(ADMIN["password"])
            admin.save()

        if TourPackage.objects.exists():
            self.stdout.write(self.style.WARNING(
                "Packages already exist – nothing else seeded (use --flush to reseed)."))
            return

        # Customers
        customers = []
        for username, first, last, phone, city, country in CUSTOMERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": last, "email": f"{username}@example.com"},
            )
            if created:
                user.set_password(CUSTOMER_PASSWORD)
                user.save()
            profile = user.profile
            profile.phone, profile.city, profile.country = phone, city, country
            profile.save()
            customers.append(user)

        # Packages
        packages = []
        for title, dest, desc, days, price, seats, offset, active in PACKAGES:
            start = today + timedelta(days=offset)
            pkg = TourPackage.objects.create(
                title=title, destination=dest, description=desc, duration_days=days,
                price=Decimal(price), total_seats=seats, start_date=start,
                end_date=start + timedelta(days=days - 1), is_active=active,
            )
            if not options["no_images"]:
                pkg.image.save(f"seed-{pkg.pk}.jpg", ContentFile(make_image(dest, pkg.pk)), save=True)
            packages.append(pkg)

        # Bookings
        bookable = [p for p in packages if p.is_active]
        bookings = []
        for user in customers:
            for pkg in rng.sample(bookable, 4):
                pkg.refresh_from_db()
                travelers = rng.randint(1, 4)
                if pkg.available_seats < travelers:
                    continue
                if pkg.has_started:
                    # Historic trip: record directly as confirmed and take the seats.
                    TourPackage.objects.filter(pk=pkg.pk).update(
                        available_seats=F("available_seats") - travelers)
                    booking = Booking.objects.create(
                        user=user, package=pkg, travelers=travelers,
                        total_price=pkg.price * travelers, status=Booking.Status.CONFIRMED)
                    booked_at = now - timedelta(days=(today - pkg.start_date).days + rng.randint(20, 50))
                else:
                    booking = create_booking(user=user, package=pkg, travelers=travelers,
                                             notes=rng.choice(["", "", "Vegetarian meals please", "Window seats if possible"]))
                    roll = rng.random()
                    if roll < 0.55:
                        confirm_booking(booking.pk)
                    elif roll < 0.70:
                        cancel_booking(booking.pk, by_staff=True)
                    booked_at = now - timedelta(days=rng.randint(1, 150), hours=rng.randint(0, 23))
                Booking.objects.filter(pk=booking.pk).update(booked_at=booked_at)
                bookings.append(booking.pk)

        # Reviews on confirmed bookings
        review_count = 0
        for booking in Booking.objects.filter(pk__in=bookings, status=Booking.Status.CONFIRMED):
            if rng.random() > 0.6:
                continue
            rating, title, comment = rng.choice(REVIEWS)
            roll = rng.random()
            status = (Review.Status.APPROVED if roll < 0.75
                      else Review.Status.PENDING if roll < 0.95 else Review.Status.REJECTED)
            Review.objects.get_or_create(
                user=booking.user, package=booking.package,
                defaults={"rating": rating, "title": title, "comment": comment, "status": status,
                          "created_at": now - timedelta(days=rng.randint(0, 40))},
            )
            review_count += 1

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {len(customers)} customers, {len(packages)} packages, "
            f"{Booking.objects.count()} bookings and {Review.objects.count()} reviews."))
        self.stdout.write(f"Admin login:    {ADMIN['username']} / {ADMIN['password']}")
        self.stdout.write(f"Customer login: aarav (or priya, liam, ...) / {CUSTOMER_PASSWORD}")
