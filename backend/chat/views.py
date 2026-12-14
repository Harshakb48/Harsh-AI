import logging

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.views.decorators.http import require_GET
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny

from .services import ChatServiceError, generate_reply, select_relevant_memories
from .models import Conversation, Memory, MemorySettings, Message

logger = logging.getLogger(__name__)


@require_GET
def health_check(request):
    return JsonResponse({"status": "ok", "service": "MindForge API"})


class ChatRequestSerializer(serializers.Serializer):
    message = serializers.CharField(
        min_length=1,
        max_length=10000,
        trim_whitespace=True,
        error_messages={"blank": "Enter a message before sending."},
    )
    conversation_id = serializers.IntegerField(required=False, min_value=1)
    persist = serializers.BooleanField(required=False, default=False)


class ConversationListView(APIView):
    def get(self, request):
        conversations = Conversation.objects.filter(owner=request.user)
        return Response([
            {"id": conversation.id, "title": conversation.title,
             "created_at": conversation.created_at, "updated_at": conversation.updated_at}
            for conversation in conversations
        ])


class ConversationDetailView(APIView):
    def get(self, request, conversation_id):
        conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user)
        return Response({
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at,
            "messages": [
                {"id": message.id, "role": message.role, "content": message.content, "created_at": message.created_at}
                for message in conversation.messages.all()
            ],
        })

    def delete(self, request, conversation_id):
        conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user)
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChatView(APIView):
    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": serializer.errors["message"][0]}, status=status.HTTP_400_BAD_REQUEST)

        if not settings.GEMINI_API_KEY:
            return Response(
                {"error": "The AI service is not configured. Set GEMINI_API_KEY in backend/.env."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        conversation = None
        conversation_id = serializer.validated_data.get("conversation_id")
        if conversation_id is not None:
            conversation = get_object_or_404(Conversation, pk=conversation_id, owner=request.user)

        history = []
        if conversation is not None:
            recent_messages = conversation.messages.order_by("-created_at", "-id").values("role", "content")[
                :settings.GEMINI_CONTEXT_MAX_MESSAGES
            ]
            history = list(reversed(list(recent_messages)))

        memory_context = []
        memory_enabled = MemorySettings.objects.filter(owner=request.user).values_list("enabled", flat=True).first()
        if memory_enabled:
            saved_memories = list(
                Memory.objects.filter(owner=request.user).values("content", "category")
            )
            query_context = "\n".join([item["content"] for item in history] + [serializer.validated_data["message"]])
            memory_context = select_relevant_memories(saved_memories, query_context)

        try:
            reply = generate_reply(
                serializer.validated_data["message"],
                settings.GEMINI_API_KEY,
                settings.GEMINI_MODEL,
                history=history,
                **({"memories": memory_context} if memory_context else {}),
            )
        except ChatServiceError as exc:
            return Response({"error": str(exc)}, status=exc.status_code)
        except Exception as exc:
            logger.error("Unexpected error while generating chat response exception_type=%s", type(exc).__name__)
            return Response(
                {"error": "An unexpected server error occurred. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response_data = {"reply": reply}
        if conversation is not None or serializer.validated_data.get("persist"):
            message = serializer.validated_data["message"]
            with transaction.atomic():
                if conversation is None:
                    title = message[:77].rstrip()
                    if len(message) > 80:
                        title = title[:77].rstrip() + "..."
                    conversation = Conversation.objects.create(title=title or "New conversation", owner=request.user)
                Message.objects.create(conversation=conversation, role=Message.Role.USER, content=message)
                Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content=reply)
                conversation.save(update_fields=["updated_at"])
            response_data["conversation_id"] = conversation.id
        return Response(response_data, status=status.HTTP_200_OK)
