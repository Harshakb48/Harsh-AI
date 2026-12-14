from rest_framework import serializers

from chat.models import Conversation

from .models import AgentApproval, AgentRun, AgentStep, ToolInvocation
from .profiles import AGENT_PROFILES


class AgentRunCreateSerializer(serializers.Serializer):
    goal = serializers.CharField(min_length=1, max_length=10000, trim_whitespace=True)
    agent_key = serializers.CharField(max_length=32)
    conversation_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)

    SERVER_MANAGED_FIELDS = {
        "owner", "status", "plan", "result_summary", "error_summary",
        "created_at", "updated_at", "started_at", "completed_at",
    }

    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            supplied = self.SERVER_MANAGED_FIELDS.intersection(data.keys())
            if supplied:
                raise serializers.ValidationError({
                    field: "This field is assigned by the server and cannot be supplied."
                    for field in sorted(supplied)
                })
        return super().to_internal_value(data)

    def validate_agent_key(self, value):
        if value not in AGENT_PROFILES:
            raise serializers.ValidationError("Choose one of the available agent profiles.")
        return value

    def validate_conversation_id(self, value):
        if value is None:
            return None
        request = self.context["request"]
        try:
            return Conversation.objects.get(pk=value, owner=request.user)
        except Conversation.DoesNotExist as exc:
            raise serializers.ValidationError("Conversation not found.") from exc


class ToolInvocationSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ToolInvocation
        fields = ("id", "tool_name", "status", "result_summary", "created_at", "updated_at", "completed_at")
        read_only_fields = fields


class AgentStepSummarySerializer(serializers.ModelSerializer):
    tool_invocations = ToolInvocationSummarySerializer(many=True, read_only=True)

    class Meta:
        model = AgentStep
        fields = (
            "id", "sequence", "description", "status", "retry_count", "result_summary",
            "error_summary", "created_at", "updated_at", "started_at", "completed_at", "tool_invocations",
        )
        read_only_fields = fields


class AgentApprovalSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentApproval
        fields = ("id", "invocation_id", "action_description", "status", "created_at", "decided_at", "expires_at")
        read_only_fields = fields


class AgentRunSummarySerializer(serializers.ModelSerializer):
    owner = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = AgentRun
        fields = (
            "id", "owner", "conversation_id", "goal", "agent_key", "status", "plan",
            "result_summary", "error_summary", "created_at", "updated_at", "started_at", "completed_at",
        )
        read_only_fields = fields


class AgentRunDetailSerializer(AgentRunSummarySerializer):
    steps = AgentStepSummarySerializer(many=True, read_only=True)
    approvals = serializers.SerializerMethodField()

    class Meta(AgentRunSummarySerializer.Meta):
        fields = AgentRunSummarySerializer.Meta.fields + ("steps", "approvals")
        read_only_fields = fields

    def get_approvals(self, run):
        approvals = run.approvals.filter(owner=run.owner).select_related("invocation")
        return AgentApprovalSummarySerializer(approvals, many=True).data
