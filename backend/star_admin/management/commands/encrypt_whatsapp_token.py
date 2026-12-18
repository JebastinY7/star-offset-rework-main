from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from star_admin.utils import encrypt_secret


class Command(BaseCommand):
    help = "Encrypt the Meta WhatsApp access token so it can be pasted into settings.WHATSAPP_TOKEN_ENC."

    def handle(self, *args, **options):
        token = getpass("Meta WhatsApp access token: ").strip()
        if len(token) < 20:
            raise CommandError("That does not look like a Meta access token.")
        self.stdout.write("\nPaste this into starprinting/settings.py:\n")
        self.stdout.write(f'WHATSAPP_TOKEN_ENC = "{encrypt_secret(token)}"\n')
        self.stdout.write("\nIt only decrypts with the same SECRET_KEY (or WHATSAPP_ENC_KEY) used here.")