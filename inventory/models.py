from django.db import models

from core.models import Record

class Inventory(Record):
    medicine = models.OneToOneField("medicines.Medicine", on_delete=models.CASCADE, related_name="inventory")
    initial = models.PositiveIntegerField(default=0)
    remaining = models.PositiveIntegerField(default=0)
    threshold = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "medicine_inventory"

class Refill(Record):
    inventory = models.ForeignKey(Inventory, on_delete=models.CASCADE, related_name="history")
    change = models.IntegerField()
    balance = models.PositiveIntegerField()
    reason = models.CharField(max_length=12, choices=[("refill","Refill"),("correction","Correction"),("taken","Dose recorded")])

    class Meta:
        db_table = "refill_history"
        ordering = ["-created_at"]
