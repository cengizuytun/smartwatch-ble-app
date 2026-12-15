"""Automated test suite verifying smartwatch BLE connection and information retrieval."""

import asyncio
import unittest

from smartwatch_ble.app import format_snapshot, run_app
from smartwatch_ble.client import SmartwatchBLEClient
from smartwatch_ble.models import ConnectionState, HeartRateReading
from smartwatch_ble.transport import SimulatedBLETransport


class TestSmartwatchBLE(unittest.IsolatedAsyncioTestCase):
    """Tests for scanning, connecting, reconnecting, and reading smartwatch telemetry."""

    async def test_scan_discovers_and_filters_smartwatches(self) -> None:
        transport = SimulatedBLETransport()
        client = SmartwatchBLEClient(transport)

        all_devices = await client.scan_smartwatches(timeout=1.0)
        self.assertEqual(len(all_devices), 2)
        self.assertEqual(all_devices[0].name, "PulseWatch Pro S4")

        filtered = await client.scan_smartwatches(timeout=1.0, name_filter="FitBand")
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0].address, "DD:EE:FF:44:55:66")

    async def test_connect_and_disconnect_lifecycle(self) -> None:
        transport = SimulatedBLETransport()
        client = SmartwatchBLEClient(transport)
        devices = await client.scan_smartwatches()

        self.assertEqual(client.state, ConnectionState.DISCONNECTED)
        await client.connect(devices[0])
        self.assertEqual(client.state, ConnectionState.CONNECTED)
        self.assertEqual(client.connected_device, devices[0])

        await client.disconnect()
        self.assertEqual(client.state, ConnectionState.DISCONNECTED)
        self.assertIsNone(client.connected_device)

    async def test_auto_reconnect_on_transient_failure_and_link_drop(self) -> None:
        transport = SimulatedBLETransport(fail_first_connects=2, battery_level=91)
        client = SmartwatchBLEClient(transport, max_reconnect_attempts=3, reconnect_base_delay=0.01)
        devices = await client.scan_smartwatches()

        await client.connect(devices[0])
        self.assertEqual(client.state, ConnectionState.CONNECTED)

        # Simulate unexpected Bluetooth link drop and verify auto-recovery on next read
        transport.simulate_link_drop()
        self.assertEqual(client.state, ConnectionState.DISCONNECTED)

        battery = await client.read_battery_level()
        self.assertEqual(battery, 91)
        self.assertEqual(client.state, ConnectionState.CONNECTED)
        await client.disconnect()

    async def test_retrieve_full_smartwatch_snapshot(self) -> None:
        transport = SimulatedBLETransport(battery_level=78, base_heart_rate=74, step_count=5100)
        client = SmartwatchBLEClient(transport)
        devices = await client.scan_smartwatches()

        await client.connect(devices[0])
        snapshot = await client.fetch_snapshot()

        self.assertEqual(snapshot.device_info.manufacturer, "PulseTech Wearables")
        self.assertEqual(snapshot.device_info.model_number, "PW-PRO-S4")
        self.assertEqual(snapshot.device_info.firmware_revision, "v3.4.2")
        self.assertEqual(snapshot.battery_level, 78)
        self.assertGreaterEqual(snapshot.heart_rate_bpm, 48)
        self.assertGreater(snapshot.step_count, 5100)
        self.assertTrue(snapshot.watch_time.endswith("UTC"))

        rendered = format_snapshot(snapshot)
        self.assertIn("PulseWatch Pro S4", rendered)
        self.assertIn("78%", rendered)
        await client.disconnect()

    async def test_live_heart_rate_notifications(self) -> None:
        transport = SimulatedBLETransport(notify_interval=0.03)
        client = SmartwatchBLEClient(transport)
        devices = await client.scan_smartwatches()
        await client.connect(devices[0])

        readings: list[HeartRateReading] = []
        await client.subscribe_heart_rate(readings.append)
        await asyncio.sleep(0.12)
        await client.unsubscribe_heart_rate()

        self.assertGreaterEqual(len(readings), 2)
        for reading in readings:
            self.assertGreaterEqual(reading.bpm, 48)
            self.assertTrue(reading.sensor_contact)

        await client.disconnect()

    async def test_read_while_disconnected_raises_connection_error(self) -> None:
        transport = SimulatedBLETransport()
        client = SmartwatchBLEClient(transport)

        with self.assertRaises(ConnectionError):
            await client.read_battery_level()

    async def test_parse_16bit_heart_rate_payload(self) -> None:
        # Flags 0x03 => 16-bit BPM + sensor contact detected; 0x00C8 = 200 BPM
        reading = SmartwatchBLEClient.parse_heart_rate_payload(bytes([0x03, 0xC8, 0x00]))
        self.assertEqual(reading.bpm, 200)
        self.assertTrue(reading.sensor_contact)

    async def test_cli_end_to_end_simulator_run(self) -> None:
        exit_code = await run_app(simulate=True, live_seconds=0.05)
        self.assertEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main()
