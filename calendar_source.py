"""calendar_source.py — Read-only Google Calendar discovery for job workspaces."""

import os
from datetime import datetime, timedelta, timezone

from job_profile import CalendarEventSummary
from job_store import atomic_write_text, auth_root

try:
    from google.auth.transport.requests import Request as GoogleAuthRequest
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
except ImportError:
    GoogleAuthRequest = None
    Credentials = None
    InstalledAppFlow = None
    build = None

CALENDAR_AVAILABLE = Credentials is not None
SCOPES = ("https://www.googleapis.com/auth/calendar.readonly",)
CLIENT_FILENAME = "google_client.json"
TOKEN_FILENAME = "google_token.json"
CLIENT_ENV = "GOOGLE_OAUTH_CLIENT_JSON"

SETUP_STEPS = (
    "Create a Google Cloud project, enable Calendar API, and download a Desktop "
    "OAuth client JSON. Save it as sessions/auth/google_client.json or set "
    "GOOGLE_OAUTH_CLIENT_JSON to that file. A consent screen left in Testing "
    "mode expires refresh tokens after seven days and needs re-consent. "
    "This app only requests calendar.readonly and never writes events."
)


class CalendarError(Exception):
    """Auth or Calendar API failure."""


def client_json_path(base=None):
    env_path = (os.getenv(CLIENT_ENV) or "").strip()
    if env_path:
        return env_path
    return os.path.join(auth_root(base), CLIENT_FILENAME)


def token_path(base=None):
    return os.path.join(auth_root(base), TOKEN_FILENAME)


def has_client_json(base=None):
    return os.path.isfile(client_json_path(base))


def has_token(base=None):
    return os.path.isfile(token_path(base))


def _domain_from_email(email):
    text = (email or "").strip()
    if "@" not in text:
        return ""
    return text.split("@", 1)[1].lower()


def parse_calendar_event(raw, researched_names=None):
    """Copy display names and domains only. Never keep attendee emails."""
    data = raw or {}
    start = data.get("start") or {}
    end = data.get("end") or {}
    organizer = data.get("organizer") or {}
    names = []
    domains = []
    for person in data.get("attendees") or ():
        display = (person.get("displayName") or "").strip()
        if display:
            names.append(display)
        domain = _domain_from_email(person.get("email") or "")
        if domain and domain not in domains:
            domains.append(domain)
    org_name = (organizer.get("displayName") or "").strip()
    org_domain = _domain_from_email(organizer.get("email") or "")
    if org_domain and org_domain not in domains:
        domains.append(org_domain)
    allowed = set(researched_names or ())
    return CalendarEventSummary(
        event_id=str(data.get("id") or ""),
        summary=str(data.get("summary") or ""),
        start=str(start.get("dateTime") or start.get("date") or ""),
        end=str(end.get("dateTime") or end.get("date") or ""),
        description=str(data.get("description") or ""),
        organizer_name=org_name,
        attendee_names=names,
        company_domains=domains,
        researched_names=[name for name in names if name in allowed],
    )


def event_to_dict(event):
    return {
        "event_id": event.event_id,
        "summary": event.summary,
        "start": event.start,
        "end": event.end,
        "description": event.description,
        "organizer_name": event.organizer_name,
        "attendee_names": list(event.attendee_names),
        "company_domains": list(event.company_domains),
        "researched_names": list(event.researched_names),
    }


def load_credentials(base=None):
    if not CALENDAR_AVAILABLE:
        return None
    path = token_path(base)
    if not os.path.isfile(path):
        return None
    try:
        creds = Credentials.from_authorized_user_file(path, list(SCOPES))
    except (OSError, ValueError, TypeError):
        return None
    return creds


def save_credentials(creds, base=None):
    os.makedirs(auth_root(base), exist_ok=True)
    atomic_write_text(token_path(base), creds.to_json())


def disconnect(base=None):
    path = token_path(base)
    if os.path.isfile(path):
        os.remove(path)
        return True
    return False


def refresh_or_error(creds, base=None):
    if creds is None:
        raise CalendarError("not signed in")
    if creds.valid:
        return creds
    if creds.expired and creds.refresh_token and GoogleAuthRequest is not None:
        try:
            creds.refresh(GoogleAuthRequest())
            save_credentials(creds, base)
            return creds
        except Exception as exc:
            raise CalendarError("consent expired or revoked") from exc
    raise CalendarError("consent expired or revoked")


def connect(base=None, flow_fn=None):
    """Installed-app OAuth. Requires the user's Desktop client JSON."""
    if not CALENDAR_AVAILABLE:
        raise CalendarError("Google Calendar libraries are not installed")
    path = client_json_path(base)
    if not os.path.isfile(path):
        raise CalendarError("missing OAuth client JSON")
    runner = flow_fn or (
        lambda: InstalledAppFlow.from_client_secrets_file(path, list(SCOPES)).run_local_server(port=0)
    )
    creds = runner()
    save_credentials(creds, base)
    return creds


def list_upcoming_events(service, now=None, days=30, max_results=40):
    stamp = now or datetime.now(timezone.utc)
    end = stamp + timedelta(days=days)
    result = service.events().list(
        calendarId="primary",
        timeMin=stamp.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        timeMax=end.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        maxResults=max_results,
        singleEvents=True,
        orderBy="startTime",
    ).execute()
    items = result.get("items") or []
    return [parse_calendar_event(item) for item in items]


def fetch_upcoming(base=None, service=None, now=None):
    if service is None:
        creds = refresh_or_error(load_credentials(base), base)
        service = build("calendar", "v3", credentials=creds, cache_discovery=False)
    return list_upcoming_events(service, now=now)
