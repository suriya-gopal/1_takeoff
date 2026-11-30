"""URL routes owned by the trips app."""

from django.contrib.auth.views import (
    PasswordResetCompleteView, PasswordResetConfirmView, PasswordResetDoneView)
from django.urls import path, reverse_lazy

from . import accounts, budget, charts, dashboard, exports, itinerary, my_data, reports, safety, shell, views
from .ai import views as ai_views

app_name = "trips"

urlpatterns = [
    path("", views.home, name="home"),

    # Accounts: username/password login, signup and logout (logout accepts POST only)
    path("login/", accounts.TakeOffLoginView.as_view(), name="login"),
    path("signup/", accounts.SignUpView.as_view(), name="signup"),
    path("logout/", accounts.TakeOffLogoutView.as_view(), name="logout"),
    path("password-reset/", accounts.LimitedPasswordResetView.as_view(), name="password-reset"),
    path("password-reset/sent/", PasswordResetDoneView.as_view(template_name="accounts/password_reset_sent.html"),
         name="password-reset-sent"),
    path("reset/<uidb64>/<token>/", PasswordResetConfirmView.as_view(
        template_name="accounts/password_reset_confirm.html",
        success_url=reverse_lazy("trips:password-reset-complete")), name="password-reset-confirm"),
    path("reset/done/", PasswordResetCompleteView.as_view(template_name="accounts/password_reset_complete.html"),
         name="password-reset-complete"),

    # App shell: menu, legal pages, installable-app files
    path("account/delete/", accounts.delete_account, name="delete-account"),
    path("account/download/", my_data.download_data, name="download-data"),
    path("more/", shell.more, name="more"),
    path("terms/", shell.terms, name="terms"),
    path("privacy/", shell.privacy, name="privacy"),
    path("photo-credits/", shell.photo_credits, name="photo-credits"),
    path("offline/", shell.offline, name="offline"),
    path("manifest.webmanifest", shell.manifest, name="manifest"),
    path("sw.js", shell.service_worker, name="service-worker"),

    # Trip pages
    path("trips/", views.trip_list_view, name="trip-list"),
    path("trips/manual/", views.trip_manual_view, name="trip-manual"),
    path("trips/generic/", views.TripListView.as_view(), name="trip-list-generic"),  # the Community hub
    path("trips/highly-rated/", views.highly_rated, name="highly-rated"),
    path("trips/<int:pk>/like/", views.like_trip, name="trip-like"),
    path("trips/<int:pk>/rate/", views.rate_trip, name="trip-rate"),
    path("trips/<int:pk>/", views.TripDetailView.as_view(), name="trip-detail"),
    path("trips/<int:pk>/budget/", budget.trip_budget_page, name="trip-budget"),
    # Edit the itinerary (owner and co-owners, POST only), plus the calendar file
    path("trips/<int:pk>/items/<int:item_id>/edit/", itinerary.item_edit, name="item-edit"),
    path("trips/<int:pk>/items/<int:item_id>/swap/", itinerary.item_swap, name="item-swap"),
    path("trips/<int:pk>/items/<int:item_id>/remove/", itinerary.item_remove, name="item-remove"),
    path("trips/<int:pk>/days/<int:day>/redo/", itinerary.day_redo, name="day-redo"),
    path("trips/<int:pk>/stops/<int:stop_id>/move/", itinerary.stop_move, name="stop-move"),
    path("trips/<int:pk>/share/", itinerary.trip_share, name="trip-share"),
    path("shared/<str:token>/", itinerary.shared_trip, name="shared-trip"),
    path("trips/<int:pk>/complete/", itinerary.trip_complete, name="trip-complete"),
    path("trips/<int:pk>/leave/", itinerary.trip_leave, name="trip-leave"),
    path("trips/<int:pk>/calendar.ics", itinerary.trip_calendar, name="trip-calendar"),
    path("profile/", views.my_profile, name="my-profile"),
    path("profile/trips/", views.my_trips, name="my-trips"),
    path("trips/<int:pk>/report/", safety.report, name="trip-report"),
    path("travelers/<int:traveler_id>/block/", safety.block, name="block"),
    path("travelers/<int:traveler_id>/unblock/", safety.unblock, name="unblock"),
    path("trips/<int:pk>/requests/<int:request_id>/decide/", views.decide_join_request, name="decide-join-request"),

    # Search and plan-a-trip form
    path("trips/search/", views.TripSearchView.as_view(), name="trip-search"),
    path("trips/<int:pk>/days/", ai_views.day_plan, name="day-plan"),
    path("trips/<int:pk>/places/", ai_views.place_suggestions, name="place-suggestions"),
    path("trips/<int:pk>/packing/", ai_views.packing_list, name="packing-list"),
    path("trips/<int:pk>/packing/tick/", ai_views.packing_tick, name="packing-tick"),
    path("trips/<int:pk>/ask/", ai_views.ask_trip, name="ask-trip"),
    path("trips/new/", views.TripCreateView.as_view(), name="trip-create"),

    # Insights: charts and their definitions
    path("insights/", charts.insights_page, name="insights"),
    path("insights/specs/destinations.json", charts.destination_chart_json, name="chart-spec-destinations"),
    path("insights/specs/departures.json", charts.departure_chart_json, name="chart-spec-departures"),

    # AI usage dashboard
    path("dashboard/", dashboard.dashboard_page, name="dashboard"),
    path("dashboard/charts.json", dashboard.dashboard_charts_json, name="dashboard-charts"),
    path("api/dashboard/summary/", dashboard.api_dashboard_summary, name="api-dashboard-summary"),

    # Reports and downloads
    path("reports/", reports.ReportsView.as_view(), name="reports"),
    path("export/trips.csv", exports.export_trips_csv, name="export-trips-csv"),
    path("export/trips.json", exports.export_trips_json, name="export-trips-json"),

    # JSON API: trips and destinations
    path("api/trips/", views.api_trips, name="api-trips"),
    path("api/trips/<int:pk>/budget/", budget.api_trip_budget, name="api-trip-budget"),
    path("api/destinations/", views.DestinationsAPI.as_view(), name="api-destinations"),
    path("api/destinations/popular/", views.api_popular_destinations, name="api-destinations-popular"),

    # JSON API: chart feeds
    path("api/insights/destinations/", charts.api_destination_summary, name="api-insights-destinations"),
    path("api/insights/departures/", charts.api_monthly_departures, name="api-insights-departures"),

    # Assignment demos: the matplotlib chart image and the four response types
    path("charts/trips-by-destination.png", views.trips_by_destination_chart, name="chart-trips-by-destination"),
    path("api/ping/json/", views.api_ping_jsonresponse, name="api-ping-json"),
    path("api/ping/http-manual-json/", views.api_ping_httpresponse_manual_json, name="api-ping-http-manual-json"),
    path("api/ping/http-default/", views.api_ping_httpresponse_default, name="api-ping-http-default"),
    path("api/ping/http-text/", views.api_ping_httpresponse_text, name="api-ping-http-text"),
]
