from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from chat.services import ChatServiceError
from .models import AgentRun, AgentStep, ToolInvocation
from .service import execute_agent_task


class AgentExecuteSerializer(serializers.Serializer):
    task = serializers.CharField(min_length=1, max_length=12000, trim_whitespace=True)


class AgentExecuteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = AgentExecuteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        task = serializer.validated_data["task"]
        run = AgentRun.objects.create(
            owner=request.user,
            goal=task,
            agent_key="general",
            status=AgentRun.Status.PLANNING,
            started_at=timezone.now(),
        )
        step = None
        invocation = None
        try:
            outcome = execute_agent_task(task)
            run.plan = {"tool": outcome["tool"], "arguments": outcome["arguments"]}
            run.status = AgentRun.Status.RUNNING
            run.save(update_fields=["plan", "status", "updated_at"])
            step = AgentStep.objects.create(
                run=run, sequence=1,
                description=f"Use the {outcome['tool_label']} tool to complete the task.",
                status=AgentStep.Status.RUNNING,
                started_at=timezone.now(),
            )
            invocation = ToolInvocation.objects.create(
                step=step,
                tool_name=outcome["tool"],
                arguments=outcome["arguments"],
                status=ToolInvocation.Status.RUNNING,
            )
            invocation.result_summary = outcome["result"][:4000]
            invocation.status = ToolInvocation.Status.SUCCEEDED
            invocation.completed_at = timezone.now()
            invocation.save()
            step.result_summary = outcome["result"][:4000]
            step.status = AgentStep.Status.SUCCEEDED
            step.completed_at = timezone.now()
            step.save()
            run.result_summary = outcome["result"][:4000]
            run.status = AgentRun.Status.SUCCEEDED
            run.completed_at = timezone.now()
            run.save()
            return Response({
                "run_id": run.id,
                "status": run.status,
                "task": task,
                "tool": outcome["tool"],
                "tool_label": outcome["tool_label"],
                "result": outcome["result"],
            }, status=status.HTTP_200_OK)
        except ChatServiceError as exc:
            run.status = AgentRun.Status.FAILED
            run.error_summary = str(exc)[:500]
            run.completed_at = timezone.now()
            run.save()
            return Response({"error": str(exc)}, status=exc.status_code)
        except ValueError as exc:
            run.status = AgentRun.Status.FAILED
            run.error_summary = str(exc)[:500]
            run.completed_at = timezone.now()
            run.save()
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            run.status = AgentRun.Status.FAILED
            run.error_summary = "The agent could not complete this task."
            run.completed_at = timezone.now()
            run.save()
            return Response({"error": run.error_summary}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
