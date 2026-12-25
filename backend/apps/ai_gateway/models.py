from django.db import models
from django.utils import timezone

from shared.models import TenantModel, UUIDModel


class LLMModelConfig(TenantModel):
    provider = models.CharField(max_length=20, default="local")  # local|anthropic|openai
    model = models.CharField(max_length=80, default="local-rules-v1")
    token_cap_per_run = models.PositiveIntegerField(default=50000)

    class Meta(TenantModel.Meta):
        db_table = "llm_model_config"
        constraints = [models.UniqueConstraint(fields=["workspace"], name="uq_llm_config")]


class AITrace(TenantModel):
    run_id = models.UUIDField(null=True)
    purpose = models.CharField(max_length=30)  # icp|copy|classify|strategist
    provider = models.CharField(max_length=20)
    model = models.CharField(max_length=80)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cost = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    latency_ms = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=8, default="ok")
    error = models.CharField(max_length=300, blank=True)
    prompt_version = models.CharField(max_length=20, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "ai_trace"
