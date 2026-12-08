"""
Accounts: log in, sign up and log out with a username and password.

    /login/    custom login page (Django's LoginView with our template)
    /signup/   create an account, then sign straight in
    /logout/   POST only: signs out and returns to the home page
    /account/delete/   delete your own account
    /password-reset/   forgotten password: emails a one-time link (/reset/...)
"""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView, PasswordResetView
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import F
from django.http import HttpResponse
from django.shortcuts import redirect, render, resolve_url
from django.urls import reverse_lazy
from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import CreateView

from .access import client_address
from .ai import guardrails
from .forms import SignUpForm
from .models import JoinRequest, Traveler, Trip


class TakeOffLoginView(LoginView):
    """Login form. A visitor who is already signed in is sent on instead of seeing the form again."""

    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "You are logged in.")
        return response


class TakeOffLogoutView(LogoutView):
    """Django's logout (POST only), with a line confirming it."""

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, "You are logged out.")   # added after the old session is gone
        return response


class SignUpView(CreateView):
    """Create an account and its travel profile, sign the new user in, then continue to ?next= or home."""

    form_class = SignUpForm
    template_name = "accounts/signup.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        try:
            user = form.save()
        except IntegrityError:   # someone took the username between the check and the save
            form.add_error("username", "A user with that username already exists.")
            return self.form_invalid(form)
        Traveler.for_user(user)  # every account gets its travel profile straight away
        login(self.request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(self.request, "Your account is ready.")
        return redirect(self.get_success_url())

    def get_success_url(self):
        # Honour ?next= (the page that asked for a login) but only if it points at this site.
        next_url = self.request.POST.get("next") or self.request.GET.get("next")
        if next_url and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={self.request.get_host()}, require_https=self.request.is_secure()
        ):
            return next_url
        return resolve_url(settings.LOGIN_REDIRECT_URL)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["next"] = self.request.GET.get("next", "")
        return ctx


@login_required
def delete_account(request):
    """
    Delete your own account after typing your username. Your trips, requests, likes and saved questions go with
    it (database cascade); seats you held on other people's trips open up again.
    """
    user = request.user
    if user.is_superuser:
        raise PermissionDenied("Administrator accounts are removed from the admin site.")
    if request.method != "POST":
        return render(request, "trips/delete_account.html")
    if request.POST.get("username", "").strip() != user.username:
        return render(request, "trips/delete_account.html", {"error": "That does not match your username."}, status=400)
    with transaction.atomic():
        held = JoinRequest.objects.filter(requester__user=user, status=JoinRequest.ACCEPTED)
        Trip.objects.filter(join_requests__in=held).update(seats_open=F("seats_open") + 1)
        logout(request)
        user.delete()
    messages.success(request, "Your account and its data have been deleted.")
    return redirect("trips:home")


class LimitedPasswordResetView(PasswordResetView):
    """Django's "forgot password" form, limited so it cannot be used to flood someone's inbox."""

    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("trips:password-reset-sent")

    def post(self, request, *args, **kwargs):
        if not guardrails.allow_request(client_address(request), 5, scope="reset"):
            return HttpResponse("Too many reset requests. Please try again in an hour.", status=429)
        return super().post(request, *args, **kwargs)
