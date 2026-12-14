from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
import re


_SENSITIVE_ARGUMENT_KEYS = {
    "apikey", "password", "passwd", "authorization", "authheader", "secret", "credential",
    "accesstoken", "refreshtoken", "privatekey", "accesskey", "sessioncookie",
}
_SECRET_VALUE_PATTERN = re.compile(
    r"(?i)(?:\bbearer\s+\S+|\b(?:api[_ -]?key|password|authorization|access[_ -]?token)\s*[:=]\s*\S+)"
)


def validate_safe_tool_data(value):
    """Reject plainly labeled credentials before tool data is validated or serialized."""
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized_key = re.sub(r"[^a-z0-9]", "", str(key).lower())
            if normalized_key in _SENSITIVE_ARGUMENT_KEYS:
                raise ValidationError("Tool data cannot contain credential or authorization fields.")
            validate_safe_tool_data(nested)
    elif isinstance(value, (list, tuple)):
        for nested in value:
            validate_safe_tool_data(nested)
    elif isinstance(value, str) and _SECRET_VALUE_PATTERN.search(value):
        raise ValidationError("Tool data cannot contain credential or authorization values.")


class AgentRun(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        PLANNING = "planning", "Planning"
        AWAITING_PLAN_APPROVAL = "awaiting_plan_approval", "Awaiting plan approval"
        RUNNING = "running", "Running"
        WAITING_APPROVAL = "waiting_approval", "Waiting for approval"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="agent_runs", on_delete=models.CASCADE
    )
    conversation = models.ForeignKey(
        "chat.Conversation", related_name="agent_runs", null=True, blank=True, on_delete=models.SET_NULL
    )
    goal = models.TextField()
    agent_key = models.CharField(max_length=32)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.QUEUED)
    plan = models.JSONField(null=True, blank=True)
    result_summary = models.TextField(null=True, blank=True)
    error_summary = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["owner", "status", "created_at"], name="agent_run_owner_status_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["queued", "planning", "awaiting_plan_approval", "running", "waiting_approval", "succeeded", "failed", "cancelled"]),
                name="agent_run_valid_status",
            )
        ]

    def __str__(self):
        return f"Agent run {self.pk} ({self.status})"


class AgentStep(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"

    run = models.ForeignKey(AgentRun, related_name="steps", on_delete=models.CASCADE)
    sequence = models.PositiveIntegerField()
    description = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    retry_count = models.PositiveIntegerField(default=0)
    result_summary = models.TextField(null=True, blank=True)
    error_summary = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["sequence", "id"]
        constraints = [
            models.UniqueConstraint(fields=["run", "sequence"], name="agent_step_unique_sequence"),
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "running", "succeeded", "failed", "skipped"]),
                name="agent_step_valid_status",
            ),
        ]

    def __str__(self):
        return f"Step {self.sequence} for agent run {self.run_id}"


class ToolInvocation(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        PENDING_APPROVAL = "pending_approval", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    step = models.ForeignKey(AgentStep, related_name="tool_invocations", on_delete=models.CASCADE)
    tool_name = models.CharField(max_length=80)
    arguments = models.JSONField(default=dict, validators=[validate_safe_tool_data])
    result_summary = models.TextField(null=True, blank=True, validators=[validate_safe_tool_data])
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.REQUESTED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["requested", "pending_approval", "approved", "rejected", "running", "succeeded", "failed"]),
                name="tool_invocation_valid_status",
            )
        ]

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Tool invocation {self.tool_name} for step {self.step_id}"


class AgentApproval(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="agent_approvals", on_delete=models.CASCADE
    )
    run = models.ForeignKey(AgentRun, related_name="approvals", on_delete=models.CASCADE)
    invocation = models.ForeignKey(
        ToolInvocation, related_name="approvals", null=True, blank=True, on_delete=models.SET_NULL
    )
    action_description = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["owner", "status", "created_at"], name="agent_appr_owner_status_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "approved", "rejected", "expired"]),
                name="agent_approval_valid_status",
            )
        ]

    def clean(self):
        if self.run_id and self.owner_id and self.run.owner_id != self.owner_id:
            raise ValidationError({"owner": "Approval owner must own the associated run."})
        if self.invocation_id and self.run_id and self.invocation.step.run_id != self.run_id:
            raise ValidationError({"invocation": "Invocation must belong to the associated run."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Approval {self.pk} for agent run {self.run_id} ({self.status})"
