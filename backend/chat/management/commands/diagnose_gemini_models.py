from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "List Gemini models and check configured model generation support."

    def handle(self, *args, **options):
        api_key = settings.GEMINI_API_KEY
        if not api_key:
            raise CommandError("GEMINI_API_KEY is not configured in backend/.env.")

        try:
            from google import genai
        except ImportError as exc:
            raise CommandError("Google Gen AI SDK is not installed. Install backend/requirements.txt.") from exc

        try:
            client = genai.Client(api_key=api_key, http_options={"timeout": 30000})
            models = list(client.models.list())
        except Exception as exc:
            # Avoid printing exception text because SDK diagnostics may contain request details.
            raise CommandError(
                f"Could not list Gemini models ({type(exc).__name__}). Check connectivity and server configuration."
            ) from None

        configured_model = settings.GEMINI_MODEL.removeprefix("models/")
        configured_found = False
        configured_supports_generation = False

        for model in models:
            name = getattr(model, "name", None)
            if not isinstance(name, str) or not name:
                continue

            actions = getattr(model, "supported_actions", None) or []
            safe_actions = [str(action) for action in actions if isinstance(action, str)]
            self.stdout.write(f"{name}\t{', '.join(safe_actions)}")

            normalized_name = name.removeprefix("models/")
            if normalized_name == configured_model:
                configured_found = True
                configured_supports_generation = any(
                    action.lower() == "generatecontent" for action in safe_actions
                )

        self.stdout.write(f"Configured model listed: {'yes' if configured_found else 'no'}")
        self.stdout.write(
            "Configured model supports generateContent: "
            f"{'yes' if configured_supports_generation else 'no'}"
        )
