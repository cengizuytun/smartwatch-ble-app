"""High-level smartwatch BLE client with connection management and GATT data parsing."""

import asyncio
import struct
from typing import Callable, List, Optional

from .models import (
    ConnectionState,
    DeviceInfo,
    GATT_UUIDS,
    HeartRateReading,
    SmartwatchDevice,
    SmartwatchSnapshot,
)
from .transport import BLETransport


class SmartwatchBLEClient:
    """Manages discovery, connection lifecycle, reconnection, and telemetry retrieval."""

    def __init__(
        self,
        transport: BLETransport,
        max_reconnect_attempts: int = 3,
        reconnect_base_delay: float = 0.1,
    ) -> None:
        self._transport = transport
        self._max_reconnect_attempts = max_reconnect_attempts
        self._reconnect_base_delay = reconnect_base_delay
        self._state: ConnectionState = ConnectionState.DISCONNECTED
        self._connected_device: Optional[SmartwatchDevice] = None
        self._active_subscriptions: List[str] = []

    @property
    def state(self) -> ConnectionState:
        """Current connection state."""
        if self._state == ConnectionState.CONNECTED and not self._transport.is_connected():
            return ConnectionState.DISCONNECTED
        return self._state

    @property
    def connected_device(self) -> Optional[SmartwatchDevice]:
        """Currently connected smartwatch metadata, if any."""
        return self._connected_device

    async def scan_smartwatches(
        self,
        timeout: float = 5.0,
        name_filter: Optional[str] = None,
    ) -> List[SmartwatchDevice]:
        """Scan for nearby smartwatches, prioritizing devices advertising Heart Rate service."""
        devices = await self._transport.scan(timeout=timeout)
        if name_filter:
            needle = name_filter.lower()
            devices = [d for d in devices if needle in d.name.lower()]

        def _sort_key(dev: SmartwatchDevice) -> tuple:
            has_hr = GATT_UUIDS["HEART_RATE_SERVICE"] in [u.lower() for u in dev.service_uuids]
            return (0 if has_hr else 1, -dev.rssi)

        return sorted(devices, key=_sort_key)

    async def connect(self, device: SmartwatchDevice, timeout: float = 10.0) -> None:
        """Establish a BLE connection to the selected smartwatch with retry support."""
        self._state = ConnectionState.CONNECTING
        last_error: Optional[Exception] = None

        for attempt in range(self._max_reconnect_attempts + 1):
            try:
                await self._transport.connect(device.address, timeout=timeout)
                self._connected_device = device
                self._state = ConnectionState.CONNECTED
                return
            except ConnectionError as exc:
                last_error = exc
                if attempt < self._max_reconnect_attempts:
                    self._state = ConnectionState.RECONNECTING
                    await asyncio.sleep(self._reconnect_base_delay * (2**attempt))
            except Exception as exc:
                self._state = ConnectionState.ERROR
                raise exc

        self._state = ConnectionState.ERROR
        raise ConnectionError(f"Failed to connect to {device.address}: {last_error}")

    async def ensure_connected(self) -> None:
        """Verify the link is active, attempting auto-reconnection if it dropped."""
        if self._transport.is_connected() and self._state == ConnectionState.CONNECTED:
            return
        if self._connected_device is None:
            raise ConnectionError("No smartwatch connected. Call connect() first.")

        self._state = ConnectionState.RECONNECTING
        await self.connect(self._connected_device)

    async def disconnect(self) -> None:
        """Unsubscribe from active notifications and close the BLE connection."""
        for char_uuid in list(self._active_subscriptions):
            await self._transport.stop_notify(char_uuid)
        self._active_subscriptions.clear()
        await self._transport.disconnect()
        self._connected_device = None
        self._state = ConnectionState.DISCONNECTED

    async def read_device_info(self) -> DeviceInfo:
        """Retrieve manufacturer, model number, and firmware revision."""
        await self.ensure_connected()
        manufacturer = (
            await self._transport.read_characteristic(GATT_UUIDS["MANUFACTURER_NAME"])
        ).decode("utf-8", errors="replace").strip()
        model = (
            await self._transport.read_characteristic(GATT_UUIDS["MODEL_NUMBER"])
        ).decode("utf-8", errors="replace").strip()
        firmware = (
            await self._transport.read_characteristic(GATT_UUIDS["FIRMWARE_REVISION"])
        ).decode("utf-8", errors="replace").strip()
        return DeviceInfo(
            manufacturer=manufacturer,
            model_number=model,
            firmware_revision=firmware,
        )

    async def read_battery_level(self) -> int:
        """Read the smartwatch battery percentage (0-100)."""
        await self.ensure_connected()
        raw = await self._transport.read_characteristic(GATT_UUIDS["BATTERY_LEVEL"])
        return int(raw[0])

    async def read_heart_rate(self) -> HeartRateReading:
        """Read and parse the current heart-rate measurement."""
        await self.ensure_connected()
        raw = await self._transport.read_characteristic(GATT_UUIDS["HEART_RATE_MEASUREMENT"])
        return self.parse_heart_rate_payload(raw)

    async def read_step_count(self) -> int:
        """Read the current daily step count."""
        await self.ensure_connected()
        raw = await self._transport.read_characteristic(GATT_UUIDS["STEP_COUNT"])
        return struct.unpack("<I", raw[:4])[0]

    async def read_watch_time(self) -> str:
        """Read and format the smartwatch's Current Time characteristic."""
        await self.ensure_connected()
        raw = await self._transport.read_characteristic(GATT_UUIDS["CURRENT_TIME"])
        year, month, day, hour, minute, second = struct.unpack("<HBBBBB", raw[:7])
        return f"{year:04d}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d} UTC"

    async def fetch_snapshot(self) -> SmartwatchSnapshot:
        """Retrieve a full telemetry snapshot from the connected smartwatch."""
        await self.ensure_connected()
        if self._connected_device is None:
            raise ConnectionError("No smartwatch connected.")

        device_info = await self.read_device_info()
        battery = await self.read_battery_level()
        hr = await self.read_heart_rate()
        steps = await self.read_step_count()
        watch_time = await self.read_watch_time()

        return SmartwatchSnapshot(
            device=self._connected_device,
            device_info=device_info,
            battery_level=battery,
            heart_rate_bpm=hr.bpm,
            step_count=steps,
            watch_time=watch_time,
        )

    async def subscribe_heart_rate(
        self,
        on_reading: Callable[[HeartRateReading], None],
    ) -> None:
        """Subscribe to live heart-rate notifications from the smartwatch."""
        await self.ensure_connected()
        char_uuid = GATT_UUIDS["HEART_RATE_MEASUREMENT"]

        def _handler(_uuid: str, data: bytearray) -> None:
            reading = self.parse_heart_rate_payload(bytes(data))
            on_reading(reading)

        await self._transport.start_notify(char_uuid, _handler)
        if char_uuid not in self._active_subscriptions:
            self._active_subscriptions.append(char_uuid)

    async def unsubscribe_heart_rate(self) -> None:
        """Stop receiving live heart-rate notifications."""
        char_uuid = GATT_UUIDS["HEART_RATE_MEASUREMENT"]
        await self._transport.stop_notify(char_uuid)
        if char_uuid in self._active_subscriptions:
            self._active_subscriptions.remove(char_uuid)

    @staticmethod
    def parse_heart_rate_payload(payload: bytes) -> HeartRateReading:
        """Decode Bluetooth SIG Heart Rate Measurement (0x2A37) bytes."""
        if len(payload) < 2:
            raise ValueError("Heart rate payload too short")
        flags = payload[0]
        is_uint16 = bool(flags & 0x01)
        sensor_contact = bool(flags & 0x02)
        if is_uint16:
            if len(payload) < 3:
                raise ValueError("16-bit heart rate payload truncated")
            bpm = int.from_bytes(payload[1:3], byteorder="little")
        else:
            bpm = payload[1]
        return HeartRateReading(bpm=bpm, sensor_contact=sensor_contact)
