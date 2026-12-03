import logging

from django import forms
from django.db import connection
from django.db.models import Count, Sum
from django.http import Http404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, render, redirect


from .models import Transaction

security_log = logging.getLogger("security")

def audit(message, *args):
    # FLAW 5: security events (logins, blocked access, deletes) are thrown away,
    # so an attack leaves no trace anywhere.
    pass

    # FIX 5: delete "pass", uncomment the line below and LOGGING in settings.py
    # security_log.info(message, *args)


class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = ["description", "amount", "date", "category", "note"]
        widgets = {"date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})}


def home(request):
    return render(request, "home.html")


def register_view(request):
    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not username or not password:
            error = "Username and password are required to register."
        elif User.objects.filter(username=username).exists():
            error = "This username is taken. Try again."
        else:
            from django.contrib.auth.password_validation import validate_password
            from django.core.exceptions import ValidationError
            try:
                validate_password(password, User(username=username))
            except ValidationError as e:
                return render(request, "register.html", {"error": " ".join(e.messages)})
            user = User.objects.create_user(username=username, password=password)

            audit("New user registered: user=%s", username)
            login(request, user)
            return redirect("transaction_list")
    return render(request, "register.html", {"error": error})


def login_view(request):
    error = None
    if request.method == "POST":
        username = request.POST.get("username", "")
        password = request.POST.get("password", "")
        ip = request.META.get("REMOTE_ADDR")

        # FLAW 4: no limit on login attempts, so passwords can be brute forced.
        user = authenticate(request, username=username, password=password)

        # FIX 4: replace the line above with this (blocks username+ip for 5 minutes after 5 failures)
        # from django.core.cache import cache
        # key = f"login_fail:{username.lower()}:{ip}"
        # fail_count = cache.get(key, 0)
        # if fail_count >= 5:
        #     audit("Login blocked, too many failures: user=%s ip=%s", username, ip)
        #     return render(request, "login.html",
        #                   {"error": "Too many failed attempts. Try again in 5 minutes."})
        # user = authenticate(request, username=username, password=password)
        # if user is None:
        #     fail_count += 1
        #     cache.set(key, fail_count, timeout=300)
        # else:
        #     cache.delete(key)

        if user is not None:
            audit("Login success: user=%s ip=%s", username, ip)
            login(request, user)
            return redirect("transaction_list")

        audit("Login failed: user=%s ip=%s", username, ip)
        error = "Invalid username or password."
        # FIX 4: replace the line above with this, so the user sees how many tries are left
        # remaining = max(0, 5 - fail_count)
        # error = f"Invalid username or password. {remaining} attempt(s) before 5 minutes lockout"

    return render(request, "login.html", {"error": error})


def logout_view(request):
    if request.method == "POST":
        logout(request)
    return redirect("home")


def load_transaction(request, pk):

    from django.http import Http404
    transaction = get_object_or_404(Transaction, pk=pk)
    if transaction.owner != request.user:
        audit("Access denied: user=%s tried to open transaction %s", request.user.username, pk)
        raise Http404
    return transaction


@login_required
def transaction_list(request):
    q = request.GET.get("q", "")
    if q:
        # FLAW 3: the search text is pasted straight into the SQL string. A search like
        #   x' UNION SELECT id, username, password, date_joined, email FROM auth_user --
        # makes the page list every user with their password hash.
        sql = (
            "SELECT id, description, amount, date, category FROM data_transaction "
            "WHERE owner_id = " + str(request.user.id) +
            " AND description LIKE '%" + q + "%'"
        )
        with connection.cursor() as cursor:
            cursor.execute(sql)
            rows = cursor.fetchall()
        transactions = [
            {"id": r[0], "description": r[1], "amount": r[2], "date": r[3], "category": r[4]}
            for r in rows
        ]

        # FIX 3: replace everything in this "if q:" block (from "sql =" .... transactions list) with: transactions = Transaction.objects.filter(owner=request.user, description__icontains=q)
    else:
        transactions = Transaction.objects.filter(owner=request.user)
    return render(request, "transaction_list.html", {"transactions": transactions, "q": q})


@login_required
def transaction_create(request):
    form = TransactionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        transaction = form.save(commit=False)
        transaction.owner = request.user
        transaction.save()
        return redirect("transaction_list")
    return render(request, "transaction_form.html", {"form": form, "title": "New transaction"})


@login_required
def transaction_detail(request, pk):
    transaction = load_transaction(request, pk)
    return render(request, "transaction_detail.html", {"transaction": transaction})


@login_required
def transaction_edit(request, pk):
    transaction = load_transaction(request, pk)
    form = TransactionForm(request.POST or None, instance=transaction)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("transaction_detail", pk=transaction.pk)
    return render(request, "transaction_form.html", {"form": form, "title": "Edit transaction"})


@login_required
def transaction_delete(request, pk):
    transaction = load_transaction(request, pk)
    if request.method == "POST":
        audit("Transaction deleted: id=%s by user=%s", pk, request.user.username)
        transaction.delete()
    return redirect("transaction_list")


@login_required
def admin_overview(request):
    # FLAW 1: the menu link is only hidden for non staff users (see base.html), but
    # this view never checks the role. Any logged in user can open /site-admin/ directly.

    # FIX 1: uncomment this so only staff can open the page
    # from django.core.exceptions import PermissionDenied
    # if not request.user.is_staff:
    #     audit("Admin page denied: user=%s", request.user.username)
    #     raise PermissionDenied

    users = User.objects.annotate(n=Count("transactions"), total=Sum("transactions__amount"))
    return render(request, "admin_overview.html", {"users": users})