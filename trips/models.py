"""
Data model for TakeOff — a community-driven trip planning app.

The model is built around one central idea from the product design:
a Trip is an ordered sequence of city stays (TripStop), and everything a
user picks transport, hotels, activities, food, rentals, hangs off the
stop it belongs to. That is why TripStop sits between Trip and
ItineraryItem instead of items pointing straight at the Trip: when a user
drags a city into a new position, all of that city's items travel with it.
"""

from datetime import date

from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from .place_name import place_name


class Destination(models.Model):
    """
    Represents a real-world city (or town) a user can travel to or from.

    This is the shared reference table for the whole app. Trips, stops and
    a traveler's home location all point at the same Destination row so that
    recommendations, "popular trips" and community search can be grouped by
    place instead of by free-text strings the user typed.
    """

    destination_id = models.AutoField(primary_key=True)

    name = models.CharField(max_length=80)                 # e.g. "Florence"
    country = models.CharField(max_length=60)              # e.g. "Italy"
    iata_code = models.CharField(
        max_length=3,
        blank=True,
        default="",
        help_text="Primary airport code, e.g. FLR. Blank if the city has no airport.",
    )
    timezone = models.CharField(max_length=40, default="UTC")
    avg_daily_cost_usd = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        default=0,
        help_text="Rough per-person daily spend, used to sanity-check trip budgets.",
    )

    class Meta:
        # Group cities by country, then alphabetically — how a picker would show them.
        ordering = ["country", "name"]
        constraints = [
            # "Springfield" exists in many countries, so neither field is unique
            # on its own, but the pair must be.
            models.UniqueConstraint(
                fields=["name", "country"],
                name="uniq_destination_name_per_country",
            )
        ]

    def __str__(self):
        return f"{self.name}, {self.country}"


class Traveler(models.Model):
    """
    Represents a user's public travel profile, extending Django's auth User.

    It exists separately from User because the login/account concern (password,
    email, permissions) is different from the social concern (display name, bio,
    home city, verified badge). The verified flag backs the design note about
    giving a tick to people who sign up with a .edu or company domain, which is
    what makes strangers comfortable joining each other's trips.
    """

    traveler_id = models.AutoField(primary_key=True)

    # ONE-TO-ONE: exactly one profile per account, and it dies with the account.
    # CASCADE is correct here — a profile with no login behind it is orphaned data.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="traveler",
    )

    display_name = models.CharField(max_length=60)
    bio = models.CharField(max_length=200, blank=True, default="")

    # SET_NULL: removing a city from the catalog must never delete a person.
    # The profile survives with an unset home city, which the UI can prompt to fix.
    home_city = models.ForeignKey(
        Destination,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="residents",
    )

    is_domain_verified = models.BooleanField(
        default=False,
        help_text="True when the account email is on a verified .edu / company domain.",
    )
    joined_on = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ["display_name"]

    def __str__(self):
        return f"{self.display_name}{' (verified)' if self.is_domain_verified else ''}"

    # Email domains that earn the verified tick, once Google has confirmed the address.
    VERIFIED_SUFFIXES = (".edu",)

    @classmethod
    def google_confirms(cls, extra_data):
        """True when a Google account's data holds a confirmed address on a verified domain."""
        email = (extra_data or {}).get("email", "").lower()
        return bool((extra_data or {}).get("email_verified")) and email.endswith(cls.VERIFIED_SUFFIXES)

    @classmethod
    def for_user(cls, user):
        """
        The travel profile of a signed-in account, created on first use.

        Every login path (username/password signup, Google, an admin-made account) ends up here, so
        each account gets exactly one profile without a separate setup step.

        The tick is only ever added here, never removed, so one an admin set by hand stays.
        """
        profile, _ = cls.objects.get_or_create(
            user=user,
            defaults={"display_name": (user.get_full_name() or user.username)[:60]},
        )
        if not profile.is_domain_verified and any(
            cls.google_confirms(a.extra_data) for a in SocialAccount.objects.filter(user=user, provider="google")
        ):
            profile.is_domain_verified = True
            profile.save(update_fields=["is_domain_verified"])
        return profile


class Trip(models.Model):
    """
    Represents one planned journey owned by a single traveler.

    A Trip holds the constraints the user gives on the trip-input screen:
    dates, budget range, group size, plus whether the trip is private or
    posted to the community for others to join. It is the parent record that
    stops and itinerary items are attached to.
    """

    PRIVATE = "private"
    PUBLIC = "public"
    VISIBILITY_CHOICES = [
        (PRIVATE, "Private (only me)"),
        (PUBLIC, "Public (open to join requests)"),
    ]

    DRAFT = "draft"
    PLANNED = "planned"
    COMPLETED = "completed"
    STATUS_CHOICES = [
        (DRAFT, "Draft"),
        (PLANNED, "Planned"),
        (COMPLETED, "Completed"),
    ]

    MOODS = ["Food", "Culture", "Outdoors", "Nightlife", "Relaxed", "Budget first"]

    trip_id = models.AutoField(primary_key=True)

    # CASCADE: a trip has no meaning without its owner. If the account is
    # deleted the itinerary, its stops and its items should all disappear too.
    owner = models.ForeignKey(
        Traveler,
        on_delete=models.CASCADE,
        related_name="trips",
    )

    title = models.CharField(max_length=100)               # e.g. "Northern Italy by rail"
    start_date = models.DateField()
    end_date = models.DateField()

    budget_min_usd = models.DecimalField(max_digits=9, decimal_places=2, default=0)
    budget_max_usd = models.DecimalField(max_digits=9, decimal_places=2, default=0)

    group_size = models.PositiveSmallIntegerField(default=1)
    seats_open = models.PositiveSmallIntegerField(
        default=0,
        help_text="How many companions the poster will still accept. 0 = closed.",
    )

    visibility = models.CharField(max_length=10, choices=VISIBILITY_CHOICES, default=PRIVATE)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)

    # Where the traveler starts from, and whether they come back to it. Free text, because the
    # starting city does not have to be one of the cities in the catalog.
    origin_city = models.CharField(max_length=80, blank=True, default="")
    round_trip = models.BooleanField(default=True)
    # The trip's moods ("Food, Culture"), picked from MOODS on the form. They go into the AI day-plan prompt.
    moods = models.CharField(max_length=200, blank=True, default="")
    # Secret part of the read-only share link. Empty means the trip is not shared.
    share_token = models.CharField(max_length=43, blank=True, default="", db_index=True)

    # MANY-TO-MANY through an explicit join model. Declared here so that
    # trip.companions.all() reads naturally, while JoinRequest still carries
    # the extra columns (status, message, timestamp) a plain M2M cannot hold.
    companions = models.ManyToManyField(
        Traveler,
        through="JoinRequest",
        related_name="joined_trips",
        blank=True,
    )

    def co_owners(self):
        """Travelers whose request to join was accepted. They plan the trip with the owner."""
        return Traveler.objects.filter(join_requests__trip=self, join_requests__status=JoinRequest.ACCEPTED)

    def can_plan(self, traveler):
        """The owner and accepted companions may use the planning tools (drafts, places)."""
        return traveler == self.owner or self.co_owners().filter(pk=traveler.pk).exists()

    # File name of the landmark photo in static/trips/img/cities/, chosen by refresh_cover_photo().
    cover_photo = models.CharField(max_length=60, blank=True, default="", editable=False)

    class Meta:
        # Soonest departures first — what a "my trips" list should show.
        ordering = ["start_date", "title"]
        constraints = [
            # The same person should not create two identically named trips
            # leaving on the same day; that is almost always a double submit.
            models.UniqueConstraint(
                fields=["owner", "title", "start_date"],
                name="uniq_trip_title_per_owner_per_start",
            ),
            # Guards the date range at the database level, not just in forms.
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="trip_end_date_after_start_date",
            ),
        ]

    def __str__(self):
        return f"{self.title} ({self.start_date} to {self.end_date})"

    def get_absolute_url(self):
        """URL of this trip's detail page.

        Templates use {{ trip.get_absolute_url }} instead of building the link by hand,
        and CreateView redirects here after a trip is saved. The route name must match
        the one in trips/urls.py.
        """
        return reverse("trips:trip-detail", kwargs={"pk": self.pk})

    @classmethod
    def complete_finished(cls):
        """Mark planned trips whose end date has passed as completed; returns how many changed.

        Called when the community lists are read, so a trip that is over leaves the Planned list on its own
        (and the dated-in-the-past seed trips show up under Completed) without a scheduled job.
        """
        return cls.objects.filter(status=cls.PLANNED, end_date__lt=date.today()).update(status=cls.COMPLETED)

    @property
    def is_over(self):
        """Marked completed, or its last day has passed."""
        return self.status == self.COMPLETED or self.end_date < date.today()

    def can_rate(self, traveler):
        """Went on it (join request accepted, so never the owner), and it is both completed and past its dates."""
        return (self.status == self.COMPLETED and self.end_date <= date.today()
                and self.join_requests.filter(requester=traveler, status=JoinRequest.ACCEPTED).exists())

    @property
    def other_year(self):
        """True when a card must show the year, because the dates are not in this one."""
        return self.start_date.year != date.today().year or self.end_date.year != date.today().year

    @property
    def duration_nights(self):
        """Total nights the trip spans, used to check against nights per stop."""
        return (self.end_date - self.start_date).days

    def cover_city(self):
        """
        The city the card's colour block names: the first stop, unless that is where the trip starts from (the typed
        origin city, else the owner's home city) and the trip goes on somewhere else.
        """
        cities = [stop.destination for stop in sorted(self.stops.all(), key=lambda stop: stop.position)]
        if len(cities) > 1:
            origin = self.origin_city.strip().lower()
            first = cities[0]
            if (first.name.lower() == origin) if origin else (first.pk == self.owner.home_city_id):
                return cities[1]
        return cities[0] if cities else None

    @staticmethod
    def pick_photo(city, exclude_pk=None):
        """The city's photo used by the fewest other trips (the first listed on a tie), or None if it has none."""
        from .ai import retrieval  # imported here so loading the models does not load the AI libraries

        photos = retrieval.city_photos().get(f"{city.name}, {city.country}", []) if city else []
        others = Trip.objects.exclude(pk=exclude_pk).filter(cover_photo__in=[p["file"] for p in photos])
        used = dict(others.order_by().values_list("cover_photo").annotate(models.Count("pk")))
        return min(photos, key=lambda p: used.get(p["file"], 0), default=None)

    def refresh_cover_photo(self):
        """Keep the photo while it still shows the cover city; otherwise take that city's least used one."""
        from .ai import retrieval

        city = self.cover_city()
        photos = retrieval.city_photos().get(f"{city.name}, {city.country}", []) if city else []
        if self.cover_photo in [p["file"] for p in photos]:
            return
        chosen = Trip.pick_photo(city, exclude_pk=self.pk)
        self.cover_photo = chosen["file"] if chosen else ""
        Trip.objects.filter(pk=self.pk).update(cover_photo=self.cover_photo)

    @property
    def photo(self):
        """The chosen photo with its alt text and credit, or None to show the drawn scenery."""
        if not self.cover_photo:
            return None
        from .ai import retrieval

        return next((p for listed in retrieval.city_photos().values() for p in listed if p["file"] == self.cover_photo), None)

    @property
    def cover_code(self):
        """Short label for the card's colour block: that city's airport code, else its first three letters."""
        city = self.cover_city()
        return (city.iata_code or city.name[:3]).upper() if city else ""

    @property
    def cover_tone(self):
        """Which of five colours the card's block uses. Set by the same city, so trips to one place match."""
        city = self.cover_city()
        return city.destination_id % 5 if city else 0


class TripStop(models.Model):
    """
    Represents one city stay inside a trip, at a fixed position in the route.

    This is the model behind the drag-to-reorder route screen: `position` is
    the order the cities are visited in and `nights` is how long the traveler
    stays. It exists as its own table because a trip visits many cities and a
    city appears in many trips, and each pairing needs its own order and
    length of stay.
    """

    stop_id = models.AutoField(primary_key=True)

    # CASCADE: stops are parts of a trip, not independent records.
    trip = models.ForeignKey(
        Trip,
        on_delete=models.CASCADE,
        related_name="stops",
    )

    # PROTECT: a Destination is shared reference data. Deleting "Rome" while
    # live itineraries point at it would silently gut people's trips, so the
    # database refuses and forces an admin to deal with it deliberately.
    destination = models.ForeignKey(
        Destination,
        on_delete=models.PROTECT,
        related_name="stops",
    )

    position = models.PositiveSmallIntegerField(
        help_text="1-based order of this city within the route.",
    )
    nights = models.PositiveSmallIntegerField(default=1)
    notes = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        # Route order is the only sensible default for a stop list.
        ordering = ["trip", "position"]
        constraints = [
            # Two cities cannot share slot 3 of the same trip.
            models.UniqueConstraint(
                fields=["trip", "position"],
                name="uniq_stop_position_per_trip",
            ),
            # And a trip cannot list the same city twice (a return leg is
            # modelled as transport, not as a duplicate stay).
            models.UniqueConstraint(
                fields=["trip", "destination"],
                name="uniq_destination_per_trip",
            ),
        ]

    def __str__(self):
        return f"{self.position}. {self.destination.name} ({self.nights}n)"


class ItineraryItem(models.Model):
    """
    Represents a single thing the traveler has chosen- a flight, a hotel
    night, a museum, a dinner, a scooter rental attached to one city stop.

    The category field is what powers the "levels" planning screen, where each
    category is browsed independently and in any order. Booking happens off
    platform, so the model stores a link and a status rather than a real
    reservation, including the partially-booked case.
    """

    TRANSPORT = "transport"
    HOTEL = "hotel"
    ACTIVITY = "activity"
    FOOD = "food"
    RENTAL = "rental"
    CATEGORY_CHOICES = [
        (TRANSPORT, "Transport"),
        (HOTEL, "Hotel / stay"),
        (ACTIVITY, "Place or activity"),
        (FOOD, "Food"),
        (RENTAL, "Rental"),
    ]

    NOT_BOOKED = "not_booked"
    PARTIAL = "partial"
    BOOKED = "booked"
    BOOKING_STATUS_CHOICES = [
        (NOT_BOOKED, "Not booked"),
        (PARTIAL, "Partially booked"),
        (BOOKED, "Booked"),
    ]

    item_id = models.AutoField(primary_key=True)

    # CASCADE: an item belongs to one stop. Remove the city from the route and
    # the museum ticket picked in that city goes with it.
    stop = models.ForeignKey(
        TripStop,
        on_delete=models.CASCADE,
        related_name="items",
    )

    category = models.CharField(max_length=12, choices=CATEGORY_CHOICES)
    title = models.CharField(max_length=120)               # e.g. "Uffizi Gallery"

    day_number = models.PositiveSmallIntegerField(
        help_text="Which day of the whole trip this falls on (day 1 = departure day).",
    )
    start_time = models.TimeField(null=True, blank=True)

    estimated_cost_usd = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    booking_url = models.URLField(blank=True, default="")
    booking_status = models.CharField(
        max_length=12,
        choices=BOOKING_STATUS_CHOICES,
        default=NOT_BOOKED,
    )
    is_hidden_gem = models.BooleanField(default=False)
    notes = models.CharField(max_length=200, blank=True, default="")
    # True for items the day-by-day draft created, so "redo this day" replaces those and never a hand-made item.
    ai_planned = models.BooleanField(default=False)

    class Meta:
        # Day-wise itinerary order: by day, then by clock time within the day.
        ordering = ["day_number", "start_time", "item_id"]
        constraints = [
            # Stops the same activity being added twice to the same day of the
            # same city, which is the common double-tap mistake on mobile.
            models.UniqueConstraint(
                fields=["stop", "day_number", "title"],
                name="uniq_item_per_stop_per_day",
            )
        ]

    # For display only: the place's name. The stored title is unchanged.
    @property
    def headline(self):
        return place_name(self.title)

    @property
    def activity(self):
        """The full wording, only when it says more than the place name (not just "Visit the")."""
        rest = self.title.removeprefix("Visit ").removeprefix("Explore ").removeprefix("the ")
        return "" if rest == self.headline else self.title

    def __str__(self):
        return f"Day {self.day_number}: {self.title} [{self.get_category_display()}]"


class JoinRequest(models.Model):
    """
    Represents one traveler asking to join another traveler's public trip.

    This is the community-matching layer. It is a through table rather than a
    plain many-to-many because a request carries state the poster acts on:
    a message, an accept/decline decision, and when it was made.
    """

    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    STATUS_CHOICES = [
        (PENDING, "Pending"),
        (ACCEPTED, "Accepted"),
        (DECLINED, "Declined"),
    ]

    request_id = models.AutoField(primary_key=True)

    # CASCADE on both sides: a request is meaningless if either the trip it
    # points at or the person who made it no longer exists.
    trip = models.ForeignKey(
        Trip,
        on_delete=models.CASCADE,
        related_name="join_requests",
    )
    requester = models.ForeignKey(
        Traveler,
        on_delete=models.CASCADE,
        related_name="join_requests",
    )

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    message = models.CharField(max_length=300, blank=True, default="")
    requested_at = models.DateTimeField(auto_now_add=True)
    # How many times the owner has declined this person. After MAX_DECLINES they cannot ask again.
    decline_count = models.PositiveSmallIntegerField(default=0)
    MAX_DECLINES = 2

    class Meta:
        # Newest requests first — this list is a poster's inbox.
        ordering = ["-requested_at", "requester"]
        constraints = [
            # One request per person per trip. Re-asking edits the existing row.
            models.UniqueConstraint(
                fields=["trip", "requester"],
                name="uniq_join_request_per_trip_per_traveler",
            )
        ]

    def __str__(self):
        return f"{self.requester.display_name} -> {self.trip.title} ({self.status})"


class TripLike(models.Model):
    """One traveler liking one public trip. Liking again takes the like back (see views.like_trip)."""

    like_id = models.AutoField(primary_key=True)
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="likes")
    traveler = models.ForeignKey(Traveler, on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # A person can like a trip only once.
            models.UniqueConstraint(fields=["trip", "traveler"], name="uniq_like_per_trip_per_traveler"),
        ]

    def __str__(self):
        return f"{self.traveler} likes {self.trip}"


class TripRating(models.Model):
    """
    1 to 5 stars from someone who went on a finished trip (see Trip.can_rate). The owner does not rate their own
    trip. Likes are separate: anyone may like a plan, only travellers may say how it went.
    """

    rating_id = models.AutoField(primary_key=True)
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="ratings")
    traveler = models.ForeignKey(Traveler, on_delete=models.CASCADE, related_name="ratings")
    stars = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["trip", "traveler"], name="uniq_rating_per_trip_per_traveler"),
            models.CheckConstraint(condition=models.Q(stars__gte=1, stars__lte=5), name="rating_stars_1_to_5"),
        ]

    def __str__(self):
        return f"{self.traveler} gave {self.trip} {self.stars} stars"


class PackingTick(models.Model):
    """
    One ticked item on a member's packing list for a trip.

    The list itself is generated (and cached) from the trip, so only the ticks are stored: one row
    per (trip, traveler, item text). Unticking deletes the row. Ticks are per traveler, so companions
    on a public trip each keep their own checklist.
    """

    tick_id = models.AutoField(primary_key=True)
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="packing_ticks")
    traveler = models.ForeignKey(Traveler, on_delete=models.CASCADE, related_name="packing_ticks")
    item = models.CharField(max_length=120)
    ticked_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["trip", "item"]
        constraints = [
            models.UniqueConstraint(fields=["trip", "traveler", "item"], name="one_tick_per_item"),
        ]

    def __str__(self):
        return f"{self.traveler.display_name}: {self.item} ({self.trip})"


class AIRequest(models.Model):
    """
    One call to an AI feature: who used what, how long it took, how many tokens it used and what it cost.

    Rows are written by the AI pages (see trips/ai/telemetry.py) and read by the AI usage dashboard. The
    member's question is kept only for "Ask about this trip", in its cleaned form, and is never shown
    one by one: the dashboard only reports topics and counts.
    """

    FEATURES = [
        ("ask", "Ask about this trip"),
        ("day_plan", "Day-by-day draft"),
        ("place_check", "Place check"),
        ("places", "Place suggestions"),
        ("packing", "Packing list"),
    ]
    STATUSES = [
        ("ok", "Answered"),
        ("no_match", "Not covered"),
        ("fallback", "Sources only"),
        ("refused", "Refused input"),
        ("rate_limited", "Rate limited"),
        ("unavailable", "Unavailable"),
        ("failed", "Failed"),
    ]
    RUNTIMES = [("local", "On-device model"), ("hosted", "Hosted model")]
    ORIGINS = [("live", "Live use"), ("evaluation", "Evaluation run"), ("simulated", "Simulated")]

    request_id = models.AutoField(primary_key=True)
    created_at = models.DateTimeField(db_index=True)
    feature = models.CharField(max_length=20, choices=FEATURES)
    runtime = models.CharField(max_length=10, choices=RUNTIMES, default="local")
    model_name = models.CharField(max_length=120, blank=True)
    # CASCADE: the Privacy page promises the questions a member asked are deleted with their account.
    traveler = models.ForeignKey(Traveler, null=True, blank=True, on_delete=models.CASCADE, related_name="ai_requests")
    trip = models.ForeignKey(Trip, null=True, blank=True, on_delete=models.SET_NULL, related_name="ai_requests")
    status = models.CharField(max_length=20, choices=STATUSES, default="ok")
    topic = models.CharField(max_length=30, blank=True)
    city = models.CharField(max_length=80, blank=True)
    query_text = models.CharField(max_length=300, blank=True)
    input_chars = models.PositiveIntegerField(default=0)
    latency_ms = models.PositiveIntegerField(default=0)
    search_ms = models.PositiveIntegerField(null=True, blank=True)
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    tokens_measured = models.BooleanField(default=False)
    cost_usd = models.DecimalField(max_digits=12, decimal_places=8, default=0)
    origin = models.CharField(max_length=12, choices=ORIGINS, default="live", db_index=True)
    # Filled by `manage.py check_questions` (only when switched on): why a saved question needs a person to look.
    flag_reason = models.CharField(max_length=200, blank=True, default="")
    checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["feature", "created_at"])]

    @property
    def total_tokens(self):
        return self.prompt_tokens + self.completion_tokens

    def __str__(self):
        return f"{self.get_feature_display()} ({self.status}, {self.latency_ms} ms)"


class Report(models.Model):
    """A member's complaint about a trip or a person, for staff to review in the admin. Exactly one of the two is set."""

    OPEN, RESOLVED = "open", "resolved"
    REASONS = [("spam", "Spam or advertising"), ("harassment", "Harassment or hate"),
               ("unsafe", "Unsafe or suspicious"), ("other", "Something else")]

    reporter = models.ForeignKey(Traveler, on_delete=models.CASCADE, related_name="reports_made")
    trip = models.ForeignKey(Trip, null=True, blank=True, on_delete=models.CASCADE, related_name="reports")
    traveler = models.ForeignKey(Traveler, null=True, blank=True, on_delete=models.CASCADE,
                                 related_name="reports_about")
    reason = models.CharField(max_length=20, choices=REASONS)
    details = models.CharField(max_length=300, blank=True, default="")
    status = models.CharField(max_length=10, choices=[(OPEN, "Open"), (RESOLVED, "Resolved")], default=OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["status", "-created_at"]

    def __str__(self):
        return f"{self.reporter} reported {self.trip or self.traveler}"


class Block(models.Model):
    """`blocker` does not want to see `blocked`, or be seen by them."""

    blocker = models.ForeignKey(Traveler, on_delete=models.CASCADE, related_name="blocks_made")
    blocked = models.ForeignKey(Traveler, on_delete=models.CASCADE, related_name="blocks_received")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["blocker", "blocked"], name="one_block_per_pair")]

    def __str__(self):
        return f"{self.blocker} blocked {self.blocked}"
