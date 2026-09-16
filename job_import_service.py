"""job_import_service.py — Off-thread job URL import with cancel/progress."""

import threading

from job_import import import_job_url
from job_profile import POSTING_CHAR_CAP
from llm_engine import LLMEngine


class ImportCancelled(Exception):
    """Raised when the user cancels an in-flight job import."""


class ImportHandle:
    def __init__(self):
        self._cancel = threading.Event()
        self.thread = None

    def cancel(self):
        self._cancel.set()

    def cancelled(self):
        return self._cancel.is_set()


def default_complete_fn(engine):
    def complete(messages):
        return engine.complete_messages(
            messages, max_tokens=700, on_token=lambda _c: None, on_complete=lambda _t: None
        )

    return complete


def default_search_fn(engine):
    def search(link):
        return engine.complete_messages(
            [{"role": "user", "content": "Extract the job posting at this URL as plain text: {}".format(link)}],
            max_tokens=800,
            on_token=lambda _c: None,
            on_complete=lambda _t: None,
            use_browser_search=True,
        )

    return search


def import_job_with_llm(
    url,
    complete_fn=None,
    search_fn=None,
    should_cancel=None,
    engine=None,
    fetch_fn=None,
):
    """Fetch and parse a job URL. Optional LLM extraction. Cancellable."""
    if should_cancel and should_cancel():
        raise ImportCancelled("cancelled")
    if complete_fn is None or search_fn is None:
        engine = engine or LLMEngine(on_status=print)
        complete_fn = complete_fn or default_complete_fn(engine)
        search_fn = search_fn or default_search_fn(engine)
    fields = import_job_url(
        url,
        complete_fn=complete_fn,
        search_fn=search_fn,
        fetch_fn=fetch_fn,
    )
    if should_cancel and should_cancel():
        raise ImportCancelled("cancelled")
    description = (fields.get("description") or "")[:POSTING_CHAR_CAP]
    fields["description"] = description
    fields["job_url"] = (fields.get("job_url") or url or "").strip()
    return fields


def ui_callback(widget, fn):
    """Marshal fn onto the Tk thread via widget.after."""

    def wrapped(*args, **kwargs):
        payload = (args, kwargs)

        def run():
            fn(*payload[0], **payload[1])

        after = getattr(widget, "after", None)
        if callable(after):
            after(0, run)
            return
        fn(*args, **kwargs)

    return wrapped


def start_import_thread(
    url,
    on_done=None,
    on_error=None,
    on_progress=None,
    complete_fn=None,
    search_fn=None,
    engine=None,
    fetch_fn=None,
):
    handle = ImportHandle()

    def run():
        try:
            if on_progress:
                on_progress("Importing job post...")
            fields = import_job_with_llm(
                url,
                complete_fn=complete_fn,
                search_fn=search_fn,
                should_cancel=handle.cancelled,
                engine=engine,
                fetch_fn=fetch_fn,
            )
            if handle.cancelled():
                raise ImportCancelled("cancelled")
            if on_done:
                on_done(fields)
        except Exception as exc:
            if on_error:
                on_error(exc)

    handle.thread = threading.Thread(target=run, daemon=True, name="JobImport")
    handle.thread.start()
    return handle
