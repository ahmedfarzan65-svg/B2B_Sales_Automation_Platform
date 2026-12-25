from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class DeliverabilityPolicy(TenantModel):
    max_complaint_rate = models.DecimalField(max_digits=6, decimal_places=5, default=0.001)  # < 0.003 enforced
    max_bounce_rate = models.DecimalField(max_digits=6, decimal_places=5, default=0.05)
    min_health_score = models.DecimalField(max_digits=5, decimal_places=2, default=60)
    min_sample = models.PositiveIntegerField(default=20)

    class Meta(TenantModel.Meta):
        db_table = "deliverability_policy"
        constraints = [
            models.UniqueConstraint(fields=["workspace"], name="uq_deliverability_policy"),
            models.CheckConstraint(condition=models.Q(max_complaint_rate__lt=0.003), name="ck_complaint_limit"),
        ]


class HealthSnapshot(TenantModel):
    mailbox = models.ForeignKey("mailboxes.Mailbox", on_delete=models.CASCADE, related_name="+")
    score = models.DecimalField(max_digits=5, decimal_places=2)
    sent = models.PositiveIntegerField(default=0)
    bounced = models.PositiveIntegerField(default=0)
    complaints = models.PositiveIntegerField(default=0)
    replies = models.PositiveIntegerField(default=0)

    class Meta(TenantModel.Meta):
        db_table = "health_snapshot"
