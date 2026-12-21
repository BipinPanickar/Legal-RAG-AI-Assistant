from django.db import models


class CriminalRecord(models.Model):
    name = models.CharField(max_length=100)
    case_type = models.CharField(max_length=200)

    # ✅ NEW FIELDS (with safe defaults to avoid migration errors)
    ipc_sections = models.CharField(max_length=200, blank=True, null=True)
    court = models.CharField(max_length=200, blank=True, null=True)

    description = models.TextField()
    punishment = models.CharField(max_length=200)
    date = models.DateField()

    def __str__(self):
        return self.name