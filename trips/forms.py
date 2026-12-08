"""
Forms for user input.

* TripForm        -> the "Plan your trip" form (dates, budget range, group size,
                     "Looking for travel companions?" checkbox, ordered stops).
* JoinRequestForm -> the "Request to join" form on a trip page.
* SignUpForm      -> the "Create an account" form (username, email, password twice, agree to the terms).

Both are ModelForms: Django builds the fields from the model, validates them, and
form.save() writes the row. Extra checks in clean() turn database constraint
failures into friendly form errors instead of a 500 error page.
"""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from .ai.itinerary import MAX_DRAFT_DAYS
from .models import Destination, JoinRequest, Trip, TripStop


MAX_TRIP_NIGHTS = 60   # longer than this is almost certainly a typo in a date

DUPLICATE_TRIP = "You already have a trip with this name on that date."


class TripForm(forms.ModelForm):
    # --- Not model fields: they only exist on the form -------------------------
    # Ticking this checkbox posts the trip publicly (visibility) so it appears in
    # the community trips.
    looking_for_companions = forms.BooleanField(
        required=False,
        label="Looking for travel companions?",
        help_text="Tick to post this trip publicly so others can request to join.",
    )

    # Mood chips on the form. Only the words in Trip.MOODS are accepted; they are saved on the trip
    # as "Food, Culture" and added to the AI day-plan prompt (see ai/itinerary.draft_trip).
    moods = forms.MultipleChoiceField(
        required=False,
        choices=[(m, m) for m in Trip.MOODS],
        widget=forms.CheckboxSelectMultiple,
        label="What are you into?",
    )

    # Three ordered pickers keep the route order (stop 1, 2, 3); each one becomes
    # a TripStop row.
    stop_1 = forms.ModelChoiceField(Destination.objects.all(), label="Stop 1")
    stop_2 = forms.ModelChoiceField(Destination.objects.all(), required=False, label="Stop 2 (optional)",
                                    widget=forms.Select(attrs={"aria-label": "Stop 2 (optional)"}))
    stop_3 = forms.ModelChoiceField(Destination.objects.all(), required=False, label="Stop 3 (optional)",
                                    widget=forms.Select(attrs={"aria-label": "Stop 3 (optional)"}))

    # A list instead of free text, so the card photo and the route can rely on the city name.
    origin_city = forms.ChoiceField(required=False, label="Leaving from")

    class Meta:
        model = Trip
        # No "owner" field: the trip always belongs to the signed-in traveler (set in the view).
        fields = [
            "title", "start_date", "end_date",
            "budget_min_usd", "budget_max_usd", "group_size", "seats_open",
            "origin_city", "round_trip",
        ]
        labels = {
            "budget_min_usd": "Budget minimum (USD)",
            "budget_max_usd": "Budget maximum (USD)",
            "seats_open": "Seats open for companions",
            "round_trip": "Round trip",
        }
        help_texts = {"round_trip": "Return to your starting city"}
        widgets = {
            # type="date" gives the browser's date picker instead of a text box.
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            # inputmode brings up the number pad on a phone; autocomplete lets the phone offer a saved city.
            "title": forms.TextInput(attrs={"autocomplete": "off", "enterkeyhint": "next"}),
            "budget_min_usd": forms.NumberInput(attrs={"inputmode": "numeric", "min": 0, "step": 50}),
            "budget_max_usd": forms.NumberInput(attrs={"inputmode": "numeric", "min": 0, "step": 50}),
            "group_size": forms.NumberInput(attrs={"inputmode": "numeric", "min": 1}),
            "seats_open": forms.NumberInput(attrs={"inputmode": "numeric", "min": 0}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        names = Destination.objects.order_by("name").values_list("name", flat=True)
        self.fields["origin_city"].choices = [("", "Somewhere else")] + [(n, n) for n in names]
        # The seats box only shows when "looking for companions" is on, so it can arrive empty (= 0 seats).
        self.fields["seats_open"].required = False
        self.fields["group_size"].widget.attrs["min"] = 1  # Django would otherwise put the model's 0 here

    def clean_title(self):
        """Strip stray spaces around the title."""
        return self.cleaned_data["title"].strip()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("seats_open") is None:
            cleaned["seats_open"] = 0
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        low, high = cleaned.get("budget_min_usd"), cleaned.get("budget_max_usd")

        if start and start < timezone.localdate():
            self.add_error("start_date", "The trip cannot start in the past.")
        if start and end and end <= start:
            self.add_error("end_date", "The trip must end after it starts.")
        elif start and end and (end - start).days > MAX_TRIP_NIGHTS:
            self.add_error("end_date", f"Trips can be at most {MAX_TRIP_NIGHTS} nights long.")
        if low is not None and high is not None and high < low:
            self.add_error("budget_max_usd", "Maximum budget must be at least the minimum.")

        # One title per start date for each owner (DB constraint uniq_trip_title_per_owner_per_start).
        title = cleaned.get("title")
        if title and start and Trip.objects.filter(owner_id=self.instance.owner_id, title=title,
                                                   start_date=start).exclude(pk=self.instance.pk).exists():
            self.add_error("title", DUPLICATE_TRIP)

        # A city may appear only once per trip (DB constraint uniq_destination_per_trip).
        stops = [cleaned.get(k) for k in ("stop_1", "stop_2", "stop_3") if cleaned.get(k)]
        if len(stops) != len(set(stops)):
            self.add_error("stop_2", "Each city can appear only once in a route.")

        if cleaned.get("looking_for_companions"):
            if not cleaned.get("seats_open"):
                self.add_error("seats_open", "Open at least 1 seat if you are looking for companions.")
        return cleaned

    def stops_with_nights(self):
        """[(city, nights)] in route order: the trip's nights are split across the cities, at least 1 each."""
        cities = [self.cleaned_data[k] for k in ("stop_1", "stop_2", "stop_3") if self.cleaned_data.get(k)]
        total = (self.cleaned_data["end_date"] - self.cleaned_data["start_date"]).days
        per_stop, extra = divmod(total, len(cities))
        return [(city, max(1, per_stop + (1 if i < extra else 0))) for i, city in enumerate(cities)]

    def long_stop_note(self):
        """A note when the trip is longer than the days one AI draft covers, otherwise ''."""
        nights = sum(nights for _, nights in self.stops_with_nights())
        if nights <= MAX_DRAFT_DAYS:
            return ""
        return (f"The AI drafts up to {MAX_DRAFT_DAYS} days per trip. This one has {nights} nights, so draft the "
                "other days one at a time on the Days tab.")

    @transaction.atomic
    def save(self, commit=True):
        """Save the trip AND its ordered stops together, or neither (atomic)."""
        trip = super().save(commit=False)
        looking = self.cleaned_data["looking_for_companions"]
        trip.visibility = Trip.PUBLIC if looking else Trip.PRIVATE
        trip.status = Trip.PLANNED if looking else Trip.DRAFT
        trip.moods = ", ".join(self.cleaned_data["moods"])
        if not looking:
            trip.seats_open = 0

        if commit:
            trip.save()
            for i, (city, nights) in enumerate(self.stops_with_nights()):
                TripStop.objects.create(trip=trip, destination=city, position=i + 1, nights=nights)
        return trip


class JoinRequestForm(forms.ModelForm):
    """
    'Request to join' form. The trip comes from the URL and the requester is the signed-in
    traveler, so the only thing the form asks for is the message.
    """

    class Meta:
        model = JoinRequest
        fields = ["message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 3, "placeholder": "Say hi — no personal details until the owner accepts."})}

    def __init__(self, *args, trip=None, requester=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.trip = trip
        self.requester = requester

    def clean(self):
        cleaned = super().clean()
        requester = self.requester
        if self.trip is not None:
            if self.trip.visibility != Trip.PUBLIC or self.trip.status != Trip.PLANNED:
                raise forms.ValidationError("This trip is not open to join requests.")
            if self.trip.seats_open < 1:
                raise forms.ValidationError("No seats left on this trip.")
            if requester and requester == self.trip.owner:
                raise forms.ValidationError("You cannot request to join your own trip.")
            # One request per person per trip. Only a declined request can be sent again, and only
            # until the owner has declined this person MAX_DECLINES times.
            earlier = JoinRequest.objects.filter(trip=self.trip, requester=requester).first() if requester else None
            if earlier and earlier.status != JoinRequest.DECLINED:
                raise forms.ValidationError("You have already asked to join this trip.")
            if earlier and earlier.decline_count >= JoinRequest.MAX_DECLINES:
                raise forms.ValidationError("The owner has declined your requests, so you cannot ask again.")
        return cleaned

    def save(self, commit=True):
        # Model rule: one request per person per trip, "re-asking edits the existing row".
        req, _ = JoinRequest.objects.update_or_create(
            trip=self.trip,
            requester=self.requester,
            defaults={"message": self.cleaned_data["message"], "status": JoinRequest.PENDING},
        )
        return req


class SignUpForm(UserCreationForm):
    """Create an account with a username, an email address and a password (typed twice)."""

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),  # email keyboard, and the phone can offer its address
        help_text="For the verified tick, use Continue with Google with your university (.edu) address.",
    )
    # Not stored: it only has to be ticked. The Terms and Privacy pages say what we keep.
    agree = forms.BooleanField(
        required=True,
        label="I agree to the Terms and Privacy",
        error_messages={"required": "Please tick the box to agree to the Terms and Privacy."},
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try logging in instead.")
        return email
