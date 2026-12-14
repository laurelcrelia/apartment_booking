"""Distributed tracing with OpenTelemetry, exported to Jaeger.

Off unless OTEL_EXPORTER_OTLP_ENDPOINT is set (Compose points it at the
jaeger container), so tests and devstack run without it. When on, one trace
follows a request across the services:

- incoming requests (Flask) and calls to the other service (urllib) get
  spans; the trace context travels in the W3C traceparent header;
- every SQL statement run while handling a request or an event gets a span
  with its SQL (no parameters, so no guest names). Statements outside of
  those, like the relay polling its outbox, are not recorded;
- an event saved in the outbox carries the context of the request that
  caused it ("trace" in the envelope), so the relay's publish span and the
  other service's process span join that request's trace, even though the
  event is published later from another process. RabbitMQ messages carry the
  publish span's context in their headers.
"""
from __future__ import annotations

import os
from contextlib import contextmanager

from opentelemetry import propagate, trace
from opentelemetry.trace import SpanKind

__all__ = ["SpanKind", "current_context", "enabled", "init_tracing", "span"]

tracer = trace.get_tracer("apartment_booking")


def enabled() -> bool:
    return bool(os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"))


def init_tracing(service_name: str, app=None) -> None:  # pragma: no cover - needs Jaeger; exercised by the Compose CI job
    """Export this process's spans as service_name; also trace the Flask app if given."""
    if not enabled():
        return
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.urllib import URLLibInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.sdk.trace.sampling import ParentBased

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}),
                              sampler=ParentBased(root=_skip_untraced_queries_sampler()))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))  # endpoint from the environment
    trace.set_tracer_provider(provider)
    URLLibInstrumentor().instrument()
    _trace_sqlite(provider)
    if app is not None:
        from opentelemetry.instrumentation.flask import FlaskInstrumentor
        FlaskInstrumentor().instrument_app(app, excluded_urls="api/health")


def _trace_sqlite(provider) -> None:  # pragma: no cover - needs Jaeger; exercised by the Compose CI job
    """A span per SQL statement, also for conn.execute(...).

    Like opentelemetry-instrumentation-sqlite3, whose connection proxy only
    traces statements run through conn.cursor(); the repositories use the
    conn.execute(...) shortcut, so it is routed through a traced cursor here.
    """
    import sqlite3

    from opentelemetry.instrumentation.dbapi import DatabaseApiIntegration, TracedConnectionProxy

    class TracedConnection(TracedConnectionProxy):
        def execute(self, *args, **kwargs):
            return self.cursor().execute(*args, **kwargs)

        def executemany(self, *args, **kwargs):
            return self.cursor().executemany(*args, **kwargs)

    integration = DatabaseApiIntegration("apartment_booking.sqlite", "sqlite", {},
                                         tracer_provider=provider)
    connect = sqlite3.connect

    def traced_connect(*args, **kwargs):
        return TracedConnection(connect(*args, **kwargs), integration)

    sqlite3.connect = traced_connect  # common.db looks it up on every connection


def _skip_untraced_queries_sampler():  # pragma: no cover - needs the SDK; see init_tracing
    from opentelemetry.sdk.trace.sampling import Decision, Sampler, SamplingResult

    class SkipUntracedQueries(Sampler):
        """Records every trace except one that would start with a SQL statement
        (a CLIENT span without a parent): the relay's outbox polling, schema
        setup. Those would make a new trace every half second."""

        def should_sample(self, parent_context, trace_id, name, kind=None, attributes=None,
                          links=None, trace_state=None):
            decision = Decision.DROP if kind == SpanKind.CLIENT else Decision.RECORD_AND_SAMPLE
            return SamplingResult(decision, attributes)

        def get_description(self) -> str:
            return "SkipUntracedQueries"

    return SkipUntracedQueries()


def current_context() -> dict:
    """The active trace context as headers ({"traceparent": ...}); {} outside a trace."""
    carrier: dict = {}
    propagate.inject(carrier)
    return carrier


@contextmanager
def span(name: str, kind: SpanKind, parent: dict | None = None, **attributes):
    """Run the block in a new span, a child of the context in parent (headers) if any."""
    context = propagate.extract(parent or {})
    with tracer.start_as_current_span(name, context=context, kind=kind,
                                      attributes=attributes) as current:
        yield current
