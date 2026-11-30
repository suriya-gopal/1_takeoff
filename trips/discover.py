"""Finding public trips for a traveler: "Trips like yours"."""

from .models import Trip


def trips_like(trip):
    """
    Public trips that match `trip` on destination, dates, budget and open seats.

    Plain filtering, no scoring: a trip must visit one of the same cities, overlap in dates, overlap in
    price range and still have a free seat. Two ranges overlap when each one starts before the other ends.
    """
    return (
        Trip.objects.filter(
            visibility=Trip.PUBLIC,
            status=Trip.PLANNED,
            seats_open__gte=1,
            stops__destination__in=trip.stops.values("destination"),
            start_date__lte=trip.end_date,
            end_date__gte=trip.start_date,
            budget_min_usd__lte=trip.budget_max_usd,
            budget_max_usd__gte=trip.budget_min_usd,
        )
        .exclude(owner=trip.owner)
        .distinct()
    )
