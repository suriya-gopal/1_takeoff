"""
Add made-up members and trips, so the community, likes and star ratings have something to show.

    python manage.py seed_showcase                      # add them (safe to run twice)
    python manage.py seed_showcase --member USERNAME    # also put that member on one finished trip, to try rating
    python manage.py seed_showcase --remove             # take all of it back out

Everything here is invented. The members have addresses at sample.example (a domain reserved for examples), which
is how --remove finds them. They cannot log in and never get the verified tick. Dates are counted from today.
"""

from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from trips.models import Destination, ItineraryItem, JoinRequest, Traveler, Trip, TripLike, TripRating, TripStop

DOMAIN = "@sample.example"
MEMBERS = {"maya": "Maya P.", "jordan": "Jordan L.", "elena": "Elena R.", "sam": "Sam O.",
           "priya": "Priya N.", "lucas": "Lucas B.", "hannah": "Hannah K.", "diego": "Diego M."}
COUNTRY = {"Rome": "Italy", "Florence": "Italy", "Venice": "Italy", "Lisbon": "Portugal", "Porto": "Portugal",
           "Tokyo": "Japan", "Kyoto": "Japan", "Chicago": "United States", "New York": "United States",
           "New Orleans": "United States", "Seattle": "United States", "Reykjavik": "Iceland"}
PLACES = {
    "Rome": ["Colosseum", "Trastevere dinner walk", "Vatican Museums", "Pantheon"],
    "Florence": ["Uffizi Gallery", "Mercato Centrale lunch", "Piazzale Michelangelo at sunset"],
    "Venice": ["Rialto Market", "Vaporetto along the Grand Canal", "Burano day trip"],
    "Lisbon": ["Alfama walk", "Time Out Market", "Tram 28", "Belem Tower"],
    "Porto": ["Ribeira riverfront", "Livraria Lello", "Port cellar tasting"],
    "Tokyo": ["Senso-ji Temple", "Tsukiji Outer Market", "Shibuya Sky", "Meiji Shrine"],
    "Kyoto": ["Fushimi Inari Shrine", "Arashiyama bamboo grove", "Nishiki Market"],
    "Chicago": ["Art Institute of Chicago", "Architecture river cruise", "Millennium Park"],
    "New York": ["Central Park walk", "Brooklyn Bridge", "The Met"],
    "New Orleans": ["French Quarter walk", "Cafe du Monde", "Frenchmen Street music"],
    "Seattle": ["Pike Place Market", "Chihuly Garden and Glass", "Bainbridge ferry"],
    "Reykjavik": ["Golden Circle day tour", "Hallgrimskirkja", "Old Harbour seafood"],
}
# (title, owner, days from today to the start, [(city, nights)], budget low, high,
#  companions and the stars they gave (None: not rated), members who liked it)
FINISHED = [
    ("Rome in spring", "elena", -240, [("Rome", 5)], 900, 1400, {"maya": 5, "sam": 5, "priya": 4}, ["jordan", "lucas", "hannah", "diego"]),
    ("Italy by train", "lucas", -170, [("Rome", 3), ("Florence", 3), ("Venice", 2)], 1500, 2300, {"hannah": 5, "diego": 4}, ["maya", "elena"]),
    ("Lisbon and Porto on a budget", "priya", -200, [("Lisbon", 4), ("Porto", 3)], 700, 1100, {"jordan": 5, "elena": 4, "sam": 5}, ["maya", "lucas", "diego"]),
    ("Tokyo and Kyoto first visit", "maya", -130, [("Tokyo", 5), ("Kyoto", 4)], 1900, 2800, {"lucas": 5, "hannah": 4}, ["sam", "priya", "jordan"]),
    ("Long weekend in Chicago", "jordan", -75, [("Chicago", 3)], 450, 750, {"maya": 4, "diego": 4}, ["elena"]),
    ("New Orleans music weekend", "sam", -48, [("New Orleans", 4)], 600, 950, {"priya": 3, "lucas": 3}, ["hannah"]),
    ("Seattle fall break", "diego", -30, [("Seattle", 4)], 650, 1000, {"jordan": None}, ["maya"]),
]
# (title, owner, days from today to the start, [(city, nights)], budget low, high, seats open, liked by)
UPCOMING = [
    ("New York for the holidays", "hannah", 23, [("New York", 4)], 900, 1500, 2, ["maya", "sam", "diego"]),
    ("Iceland winter lights", "diego", 66, [("Reykjavik", 5)], 1600, 2400, 3, ["elena", "priya"]),
    ("Spring break in Lisbon", "maya", 104, [("Lisbon", 6)], 850, 1300, 2, ["jordan", "lucas", "hannah", "sam"]),
    ("Kyoto in blossom season", "priya", 126, [("Tokyo", 3), ("Kyoto", 5)], 2000, 2900, 1, ["maya"]),
]


class Command(BaseCommand):
    help = "Add (or --remove) made-up members and trips for showing the community, likes and ratings."

    def add_arguments(self, parser):
        parser.add_argument("--member", help="username to put on one finished trip, without a rating")
        parser.add_argument("--remove", action="store_true", help="delete everything this command added")

    @transaction.atomic
    def handle(self, *args, **options):
        samples = Traveler.objects.filter(user__email__endswith=DOMAIN)
        if options["remove"]:
            trips = Trip.objects.filter(owner__in=samples)
            removed = trips.count()
            trips.delete()
            samples.delete()
            User.objects.filter(email__endswith=DOMAIN).delete()
            self.stdout.write(f"Removed {removed} sample trips and their members.")
            return
        member = None
        if options["member"]:
            member = Traveler.objects.filter(user__username=options["member"]).first()
            if not member:
                raise CommandError(f"No member called {options['member']}.")
        if samples.exists():
            self.stdout.write("Sample data is already there. Use --remove first to rebuild it.")
            return

        people = {key: self.add_member(key, name) for key, name in MEMBERS.items()}
        today = timezone.localdate()
        for title, owner, offset, route, low, high, companions, likes in FINISHED:
            trip = self.add_trip(people[owner], title, today + timedelta(days=offset), route, low, high,
                                 Trip.COMPLETED, len(companions) + 1, 0)
            for key, stars in companions.items():
                JoinRequest.objects.create(trip=trip, requester=people[key], status=JoinRequest.ACCEPTED)
                if stars:
                    TripRating.objects.create(trip=trip, traveler=people[key], stars=stars)
            if member and title == "Seattle fall break":
                JoinRequest.objects.create(trip=trip, requester=member, status=JoinRequest.ACCEPTED)
                Trip.objects.filter(pk=trip.pk).update(group_size=trip.group_size + 1)
            for key in likes:
                TripLike.objects.create(trip=trip, traveler=people[key])
        for title, owner, offset, route, low, high, seats, likes in UPCOMING:
            trip = self.add_trip(people[owner], title, today + timedelta(days=offset), route, low, high,
                                 Trip.PLANNED, seats + 1, seats)
            for key in likes:
                TripLike.objects.create(trip=trip, traveler=people[key])
        self.stdout.write(f"Added {len(people)} sample members and {len(FINISHED) + len(UPCOMING)} trips.")

    def add_member(self, key, name):
        user = User(username=f"{key}.{name.split()[-1][0].lower()}", email=key + DOMAIN, first_name=name.split()[0])
        user.set_unusable_password()
        user.save()
        traveler = Traveler.for_user(user)
        traveler.display_name = name
        traveler.save(update_fields=["display_name"])
        return traveler

    def add_trip(self, owner, title, start, route, low, high, status, group_size, seats):
        trip = Trip.objects.create(
            owner=owner, title=title, start_date=start,
            end_date=start + timedelta(days=sum(nights for _, nights in route)),
            budget_min_usd=Decimal(low), budget_max_usd=Decimal(high), group_size=group_size, seats_open=seats,
            visibility=Trip.PUBLIC, status=status)
        day = 1
        for position, (city, nights) in enumerate(route, start=1):
            destination, _ = Destination.objects.get_or_create(name=city, country=COUNTRY[city])
            stop = TripStop.objects.create(trip=trip, destination=destination, position=position, nights=nights)
            for n, place in enumerate(PLACES[city][:nights]):
                food = any(word in place.lower() for word in ("dinner", "lunch", "market", "cafe", "seafood", "tasting"))
                ItineraryItem.objects.create(
                    stop=stop, title=place, day_number=day + n, start_time=time(10 if n % 2 == 0 else 15),
                    category=ItineraryItem.FOOD if food else ItineraryItem.ACTIVITY,
                    booking_status=ItineraryItem.BOOKED if status == Trip.COMPLETED else ItineraryItem.NOT_BOOKED)
            day += nights
        trip.refresh_cover_photo()
        return trip
