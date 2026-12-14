from django.contrib import admin

from .models import AgentApproval, AgentRun, AgentStep, ToolInvocation


admin.site.register((AgentRun, AgentStep, ToolInvocation, AgentApproval))
