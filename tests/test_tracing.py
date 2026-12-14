"""Trace context handling. No tracer provider is set up here, as in the other
tests: spans don't record, but trace contexts still propagate."""
import os
import unittest
from unittest import mock

from opentelemetry import trace
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags

from common import tracing
from common.events import new_event

TRACE_ID = 0x0af7651916cd43dd8448eb211c80319c
TRACEPARENT = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"


def in_request():
    """Pretend to be inside a traced request."""
    context = SpanContext(TRACE_ID, 0xb7ad6b7169203331, is_remote=True, trace_flags=TraceFlags(1))
    return trace.use_span(NonRecordingSpan(context))


class TracingTests(unittest.TestCase):
    def test_off_without_endpoint(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(tracing.enabled())
        with mock.patch.dict(os.environ, {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://jaeger:4318"}):
            self.assertTrue(tracing.enabled())

    def test_no_context_outside_a_trace(self):
        self.assertEqual(tracing.current_context(), {})

    def test_event_outside_a_trace_has_no_trace(self):
        self.assertNotIn("trace", new_event("apartment.created", {"id": 1, "version": 1}))

    def test_event_carries_the_request_trace(self):
        with in_request():
            event = new_event("apartment.created", {"id": 1, "version": 1})
        self.assertEqual(event["trace"], {"traceparent": TRACEPARENT})

    def test_span_continues_the_parent_trace(self):
        with tracing.span("process apartment.created", tracing.SpanKind.CONSUMER,
                          {"traceparent": TRACEPARENT}):
            self.assertEqual(trace.get_current_span().get_span_context().trace_id, TRACE_ID)

    def test_span_without_parent(self):
        with tracing.span("publish apartment.created", tracing.SpanKind.PRODUCER, None):
            self.assertEqual(tracing.current_context(), {})


if __name__ == "__main__":
    unittest.main()
