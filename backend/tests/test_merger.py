from app.schemas.telemetry import TelemetrySample
from app.services.telemetry_merger import TelemetryMerger


def test_merger_deduplicates_rf_and_mqtt_sample():
    merger = TelemetryMerger()
    rf = TelemetrySample(sequence=10, time_boot_ms=1000, roll_deg=1.2)
    mqtt = TelemetrySample(sequence=10, time_boot_ms=1000, temperature_c=27.5)

    first = merger.ingest(rf, "RF")
    second = merger.ingest(mqtt, "MQTT")

    assert first is second
    assert second.received_via_rf is True
    assert second.received_via_mqtt is True
    assert second.roll_deg == 1.2
    assert second.temperature_c == 27.5
    assert len(merger.history()) == 1


def test_mqtt_sample_does_not_clear_rf_link_status():
    merger = TelemetryMerger()
    rf = TelemetrySample(sequence=11, time_boot_ms=1100, rf_online=True, packet_rate_hz=4.0)
    mqtt = TelemetrySample(sequence=11, time_boot_ms=1100, mqtt_connected=True, temperature_c=28.0)

    merger.ingest(rf, "RF")
    merged = merger.ingest(mqtt, "MQTT")

    assert merged.rf_online is True
    assert merged.packet_rate_hz == 4.0
    assert merged.mqtt_connected is True
