from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Conversation, Memory, MemorySettings, MemorySuggestion
from .services import ChatServiceError, generate_memory_suggestions, is_safe_memory_text


class MemoryContentSerializer(serializers.Serializer):
    content = serializers.CharField(min_length=1, max_length=1000, trim_whitespace=True)
    category = serializers.ChoiceField(choices=Memory.Category.choices, required=False)

    def validate_content(self, value):
        if not is_safe_memory_text(value):
            raise serializers.ValidationError(
                "This item may contain sensitive personal information or credentials and cannot be saved."
            )
        return value


class MemoryEditSerializer(MemoryContentSerializer):
    content = serializers.CharField(min_length=1, max_length=1000, trim_whitespace=True, required=False)


class MemorySettingsSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()


def memory_payload(memory):
    return {
        "id": memory.id,
        "content": memory.content,
        "category": memory.category,
        "created_at": memory.created_at,
        "updated_at": memory.updated_at,
    }


def suggestion_payload(suggestion):
    return {
        "id": suggestion.id,
        "content": suggestion.content,
        "category": suggestion.category,
        "status": suggestion.status,
        "source_conversation_id": suggestion.source_conversation_id,
        "created_at": suggestion.created_at,
    }


class MemorySettingsView(APIView):
    def get(self, request):
        enabled = MemorySettings.objects.filter(owner=request.user).values_list("enabled", flat=True).first()
        return Response({"enabled": bool(enabled)})

    def patch(self, request):
        serializer = MemorySettingsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        settings_obj, _ = MemorySettings.objects.get_or_create(owner=request.user, defaults={"enabled": False})
        settings_obj.enabled = serializer.validated_data["enabled"]
        settings_obj.save(update_fields=["enabled", "updated_at"])
        return Response({"enabled": settings_obj.enabled})


class MemoryListView(APIView):
    def get(self, request):
        memories = Memory.objects.filter(owner=request.user)
        return Response([memory_payload(memory) for memory in memories])


class MemoryDetailView(APIView):
    def patch(self, request, memory_id):
        memory = get_object_or_404(Memory, pk=memory_id, owner=request.user)
        serializer = MemoryEditSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(memory, field, value)
        if serializer.validated_data:
            memory.save()
        return Response(memory_payload(memory))

    def delete(self, request, memory_id):
        memory = get_object_or_404(Memory, pk=memory_id, owner=request.user)
        memory.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemorySuggestionListView(APIView):
    def get(self, request):
        suggestions = MemorySuggestion.objects.filter(owner=request.user, status=MemorySuggestion.Status.PENDING)
        return Response([suggestion_payload(item) for item in suggestions])


class ConversationMemorySuggestionsView(APIView):
    def post(self, request, conversation_id):
        conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user)
        if not settings.GEMINI_API_KEY:
            return Response({"error": "The AI service is not configured."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        recent_messages = conversation.messages.order_by("-created_at", "-id").values("role", "content")[:settings.GEMINI_CONTEXT_MAX_MESSAGES]
        history = list(reversed(list(recent_messages)))
        if not history:
            return Response({"error": "This conversation has no messages to review."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            candidates = generate_memory_suggestions(history, settings.GEMINI_API_KEY, settings.GEMINI_MODEL)
        except ChatServiceError as exc:
            return Response({"error": str(exc)}, status=exc.status_code)

        existing = {
            item.casefold()
            for item in Memory.objects.filter(owner=request.user).values_list("content", flat=True)
        }
        existing.update(
            item.casefold()
            for item in MemorySuggestion.objects.filter(owner=request.user, status=MemorySuggestion.Status.PENDING)
            .values_list("content", flat=True)
        )
        created = []
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            content = candidate.get("content")
            category = candidate.get("category")
            if (
                not isinstance(content, str)
                or not content.strip()
                or len(content) > 1000
                or category not in Memory.Category.values
                or not is_safe_memory_text(content)
            ):
                continue
            content = content.strip()
            if content.casefold() in existing:
                continue
            suggestion = MemorySuggestion.objects.create(
                owner=request.user,
                source_conversation=conversation,
                content=content,
                category=category,
            )
            existing.add(content.casefold())
            created.append(suggestion_payload(suggestion))
        return Response({"suggestions": created}, status=status.HTTP_201_CREATED)


class ApproveMemorySuggestionView(APIView):
    def post(self, request, suggestion_id):
        suggestion = get_object_or_404(MemorySuggestion, pk=suggestion_id, owner=request.user)
        if suggestion.status != MemorySuggestion.Status.PENDING:
            return Response({"error": "This suggestion has already been reviewed."}, status=status.HTTP_409_CONFLICT)
        serializer = MemoryEditSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        content = serializer.validated_data.get("content", suggestion.content)
        category = serializer.validated_data.get("category", suggestion.category)
        if not is_safe_memory_text(content):
            return Response({"error": "This item cannot be saved because it may contain sensitive information."}, status=status.HTTP_400_BAD_REQUEST)
        if Memory.objects.filter(owner=request.user, content__iexact=content).exists():
            return Response({"error": "This memory is already saved."}, status=status.HTTP_409_CONFLICT)
        with transaction.atomic():
            memory = Memory.objects.create(owner=request.user, content=content, category=category)
            suggestion.delete()
        return Response({"memory": memory_payload(memory)}, status=status.HTTP_201_CREATED)


class DismissMemorySuggestionView(APIView):
    def delete(self, request, suggestion_id):
        suggestion = get_object_or_404(
            MemorySuggestion, pk=suggestion_id, owner=request.user, status=MemorySuggestion.Status.PENDING
        )
        suggestion.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
