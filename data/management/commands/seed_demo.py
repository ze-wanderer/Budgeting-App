# Optional: to create filler data for the application


from datetime import date
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from data.models import Transaction

class Command(BaseCommand):
    def handle(self, *args, **options):
        users = {}
        for name in ("Tom", "Liam"):
            user, created = User.objects.get_or_create(username=name)
            if created:
                user.set_password(f"{name}-demo-pass")
                user.save()
            users[name]=user

        if not Transaction.objects.exists():
            Transaction.objects.create(
                owner=users["Tom"], description="Coffee", amount="-4.50",
                date=date(2026, 12, 2), category="Food", note="late breakfast")
            Transaction.objects.create(
                owner=users["Liam"], description="Salary", amount="5500.00",
                date=date(2026, 12, 30), category="Income", note="base + end of year bonus") 

