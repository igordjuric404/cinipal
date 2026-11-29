"""OpenTelemetry setup for the orders-sync demo.

Two services go to lgtm over OTLP/HTTP, each with its own logs and metrics:
- service_name="orders-sync"
- service_name="payment-webhook" (also the loud, known TLS errors)

Export interval: 5 seconds.
The OTLP endpoint comes from OTEL_EXPORTER_OTLP_ENDPOINT (http://lgtm:4318).
"""

import time

from opentelemetry._logs import LogRecord, SeverityNumber
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource

EXPORT_INTERVAL_MS = 5000

_LEVELS = {
    "DEBUG": SeverityNumber.DEBUG,
    "INFO": SeverityNumber.INFO,
    "WARN": SeverityNumber.WARN,
    "ERROR": SeverityNumber.ERROR,
}


class ServiceLog:
    """A small log writer for one service name."""

    def __init__(self, service_name: str):
        self.service_name = service_name
        self.provider = LoggerProvider(resource=Resource.create({"service.name": service_name}))
        self.provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(), schedule_delay_millis=1000)
        )
        self._logger = self.provider.get_logger(service_name)

    def log(self, level: str, message: str, ts_ns: int | None = None, **attrs) -> None:
        ts = ts_ns if ts_ns is not None else time.time_ns()
        self._logger.emit(
            LogRecord(
                timestamp=ts,
                observed_timestamp=ts,
                severity_text=level,
                severity_number=_LEVELS[level],
                body=message,
                attributes={k: str(v) for k, v in attrs.items()},
            )
        )
        # Also print live lines to stdout, so `docker logs` shows them.
        if ts_ns is None:
            print(f"{self.service_name} {level} {message}", flush=True)

    def flush(self) -> None:
        self.provider.force_flush()

    def shutdown(self) -> None:
        self.provider.shutdown()


def make_meter_provider(service_name: str = "orders-sync") -> MeterProvider:
    """One meter provider per service, so each service has its own `job` label."""
    reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(), export_interval_millis=EXPORT_INTERVAL_MS
    )
    return MeterProvider(
        resource=Resource.create({"service.name": service_name}),
        metric_readers=[reader],
    )
