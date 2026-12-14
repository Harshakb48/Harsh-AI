from getpass import getpass

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from chat.models import Conversation


class Command(BaseCommand):
    help = "Assign unowned legacy conversations to an explicitly selected local account."

    def add_arguments(self, parser):
        parser.add_argument("--email", help="Email address of the account to create or select.")

    @transaction.atomic
    def handle(self, *args, **options):
        unowned = Conversation.objects.filter(owner__isnull=True)
        count = unowned.count()
        if count == 0:
            self.stdout.write(self.style.SUCCESS("No unowned conversations; no account was created."))
            return

        User = get_user_model()
        email = (options.get("email") or input("Email for the initial history owner: ")).strip().lower()
        if not email or "@" not in email:
            raise CommandError("Provide a valid owner email with --email.")

        user = User.objects.filter(username__iexact=email).first()
        if user is None:
            password = getpass("Password for the new initial owner account: ")
            confirmation = getpass("Confirm password: ")
            if len(password) < 8 or password != confirmation:
                raise CommandError("Passwords must match and contain at least 8 characters.")
            user = User.objects.create_user(username=email, email=email, password=password)

        updated = unowned.update(owner=user)
        self.stdout.write(self.style.SUCCESS(f"Assigned {updated} unowned conversation(s) to {user.email}."))
