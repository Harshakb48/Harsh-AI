
# MindForge - AI Agent Development Rules

## 1. Project Overview
MindForge is an advanced multi-agent AI platform.
It contains multiple specialized AI agents coordinated
by a central Orchestrator.

## 2. Technology Stack

Frontend:
- React
- TypeScript
- Tailwind CSS

Backend:
- Python
- Django
- Django REST Framework

Database:
- PostgreSQL
- pgvector

AI:
- OpenAI API
- AI Agent Orchestration
- RAG
- Tool Calling
- MCP

## 3. Development Rules

- Understand existing code before modifying it.
- Never rewrite the entire project unnecessarily.
- Make small and focused changes.
- Write clean and reusable code.
- Use meaningful variable and function names.
- Follow secure coding practices.
- Never expose API keys or passwords.
- Never execute destructive operations without approval.

## 4. AI Agent Rules

- Each agent must have a specific responsibility.
- Every agent must use structured inputs and outputs.
- Agents must have restricted tool permissions.
- Record agent execution history.
- Handle errors and timeouts.
- Require human approval for sensitive actions.

## 5. Testing Rules

- Write tests for new features.
- Run tests after code changes.
- Check for regressions.
- Never claim tests passed without running them.

## 6. Git Rules

- Use separate feature branches.
- Never push directly to main.
- Review changes before committing.
- Never force push without approval.

## 7. Codex Instructions

- Start in read-only mode when exploring the project.
- Explain the implementation plan before making changes.
- Ask before major architectural changes.
- Implement one feature at a time.
- Explain important code changes in beginner-friendly language.
