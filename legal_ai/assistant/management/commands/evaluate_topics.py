from django.core.management.base import BaseCommand
from assistant.case_classifier import evaluate


class Command(BaseCommand):
    help = "Evaluate topic predictions on held-out examples without writing model files."

    def handle(self, *args, **options):
        evaluate()
