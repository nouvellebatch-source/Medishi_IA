from backend.features.profile.schemas import PreferencesView


def default_preferences() -> PreferencesView:
    return PreferencesView(appointment_reminders=False, document_alerts=False)
