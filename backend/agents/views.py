from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AgentRun
from .profiles import AGENT_PROFILES
from .serializers import AgentRunCreateSerializer, AgentRunDetailSerializer, AgentRunSummarySerializer


class AgentProfileListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(list(AGENT_PROFILES.values()))


class AgentRunListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        runs = AgentRun.objects.filter(owner=request.user)
        return Response(AgentRunSummarySerializer(runs, many=True).data)

    def post(self, request):
        serializer = AgentRunCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        run = AgentRun.objects.create(
            owner=request.user,
            conversation=serializer.validated_data.get("conversation_id"),
            goal=serializer.validated_data["goal"],
            agent_key=serializer.validated_data["agent_key"],
            status=AgentRun.Status.QUEUED,
        )
        return Response(AgentRunDetailSerializer(run).data, status=status.HTTP_201_CREATED)


class AgentRunDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, run_id):
        run = get_object_or_404(
            AgentRun.objects.filter(owner=request.user).prefetch_related(
                "steps__tool_invocations", "approvals"
            ),
            pk=run_id,
        )
        return Response(AgentRunDetailSerializer(run).data)
