from django.conf import settings
from django.db import models


class Conversation(models.Model):
    owner = models.ForeignKey(
        "auth.User", related_name="conversations", null=True, blank=True, on_delete=models.SET_NULL
    )
    title = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]

    def __str__(self):
        return self.title


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    conversation = models.ForeignKey(Conversation, related_name="messages", on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.role} message in conversation {self.conversation_id}"


class MemorySettings(models.Model):
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, related_name="memory_settings", on_delete=models.CASCADE
    )
    enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Memory settings for user {self.owner_id}"


class Memory(models.Model):
    class Category(models.TextChoices):
        PREFERENCE = "preference", "Preference"
        GOAL = "goal", "Goal"
        FACT = "fact", "Fact"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="memories", on_delete=models.CASCADE
    )
    content = models.CharField(max_length=1000)
    category = models.CharField(max_length=16, choices=Category.choices, default=Category.FACT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]

    def __str__(self):
        return f"{self.category} memory for user {self.owner_id}"


class MemorySuggestion(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="memory_suggestions", on_delete=models.CASCADE
    )
    source_conversation = models.ForeignKey(
        Conversation, related_name="memory_suggestions", null=True, blank=True, on_delete=models.SET_NULL
    )
    content = models.CharField(max_length=1000)
    category = models.CharField(max_length=16, choices=Memory.Category.choices, default=Memory.Category.FACT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.status} memory suggestion for user {self.owner_id}"
