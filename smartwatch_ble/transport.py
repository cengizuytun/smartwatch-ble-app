"""BLE transport abstraction with both a real Bleak backend and a GATT simulator."""

from abc import ABC, abstractmethod
import asyncio
from datetime import datetime, timezone
import random
import struct
from typing import Callable, Dict, List, Optional

from .models import GATT_UUIDS, SmartwatchDevice

NotificationCallback = Callable[[str, bytearray], None]


class BLETransport(ABC):
    """Abstract interface for Bluetooth Low Energy communication."""

    @abstractmethod
    async def scan(self, timeout: float = 5.0) -> List[SmartwatchDevice]:
        """Discover nearby BLE devices."""

    @abstractmethod
    async def connect(self, address: str, timeout: float = 10.0) -> None:
        """Establish a GATT connection to the target device address."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Close the active GATT connection."""

    @abstractmethod
    def is_connected(self) -> bool:
        """Return True if the transport currently holds an active connection."""

    @abstractmethod
    async def read_characteristic(self, char_uuid: str) -> bytes:
        """Read raw bytes from a GATT characteristic UUID."""

    @abstractmethod
    async def start_notify(self, char_uuid: str, callback: NotificationCallback) -> None:
        """Subscribe to GATT notifications for a characteristic UUID."""

    @abstractmethod
    async def stop_notify(self, char_uuid: str) -> None:
        """Unsubscribe from GATT notifications for a characteristic UUID."""


class SimulatedBLETransport(BLETransport):
    """In-memory GATT smartwatch simulator for testing and hardware-free demos."""

    def __init__(
        self,
        devices: Optional[List[SmartwatchDevice]] = None,
        battery_level: int = 84,
        base_heart_rate: int = 72,
        step_count: int = 6420,
        notify_interval: float = 0.25,
        fail_first_connects: int = 0,
    ) -> None:
        self._devices: List[SmartwatchDevice] = devices or [
            SmartwatchDevice(
                name="PulseWatch Pro S4",
                address="AA:BB:CC:11:22:33",
                rssi=-52,
                service_uuids=[
                    GATT_UUIDS["HEART_RATE_SERVICE"],
                    GATT_UUIDS["BATTERY_SERVICE"],
                    GATT_UUIDS["DEVICE_INFO_SERVICE"],
                ],
            ),
            SmartwatchDevice(
                name="FitBand Lite",
                address="DD:EE:FF:44:55:66",
                rssi=-71,
                service_uuids=[GATT_UUIDS["HEART_RATE_SERVICE"]],
            ),
        ]
        self._connected_address: Optional[str] = None
        self._battery_level = max(0, min(100, battery_level))
        self._base_heart_rate = base_heart_rate
        self._step_count = step_count
        self._notify_interval = notify_interval
        self._fail_first_connects = fail_first_connects
        self._connect_attempts = 0
        self._notify_tasks: Dict[str, asyncio.Task[None]] = {}
        self._rng = random.Random(42)

    async def scan(self, timeout: float = 5.0) -> List[SmartwatchDevice]:
        await asyncio.sleep(min(0.05, timeout))
        return list(self._devices)

    async def connect(self, address: str, timeout: float = 10.0) -> None:
        await asyncio.sleep(min(0.02, timeout))
        self._connect_attempts += 1
        if self._connect_attempts <= self._fail_first_connects:
            raise ConnectionError(f"Simulated transient connection failure for {address}")

        matched = [d for d in self._devices if d.address.lower() == address.lower()]
        if not matched:
            raise LookupError(f"Smartwatch with address {address} not found during scan")
        self._connected_address = matched[0].address

    async def disconnect(self) -> None:
        for char_uuid in list(self._notify_tasks.keys()):
            await self.stop_notify(char_uuid)
        self._connected_address = None

    def simulate_link_drop(self) -> None:
        """Simulate an unexpected Bluetooth link loss for reconnect testing."""
        self._connected_address = None

    def is_connected(self) -> bool:
        return self._connected_address is not None

    async def read_characteristic(self, char_uuid: str) -> bytes:
        if not self.is_connected():
            raise ConnectionError("Cannot read characteristic: smartwatch is disconnected")

        uuid_lower = char_uuid.lower()
        if uuid_lower == GATT_UUIDS["BATTERY_LEVEL"]:
            return bytes([self._battery_level])
        if uuid_lower == GATT_UUIDS["MANUFACTURER_NAME"]:
            return b"PulseTech Wearables"
        if uuid_lower == GATT_UUIDS["MODEL_NUMBER"]:
            return b"PW-PRO-S4"
        if uuid_lower == GATT_UUIDS["FIRMWARE_REVISION"]:
            return b"v3.4.2"
        if uuid_lower == GATT_UUIDS["HEART_RATE_MEASUREMENT"]:
            bpm = self._next_bpm()
            # Flags byte 0x06: uint8 HR format + sensor contact supported & detected
            return bytes([0x06, bpm])
        if uuid_lower == GATT_UUIDS["STEP_COUNT"]:
            self._step_count += self._rng.randint(1, 5)
            return struct.pack("<I", self._step_count)
        if uuid_lower == GATT_UUIDS["CURRENT_TIME"]:
            now = datetime.now(timezone.utc)
            # Standard GATT Current Time (10 bytes): year(u16), month, day, hour, min, sec, dow, frac, adjust
            return struct.pack(
                "<HBBBBBBBB",
                now.year,
                now.month,
                now.day,
                now.hour,
                now.minute,
                now.second,
                now.isoweekday(),
                0,
                0,
            )

        raise KeyError(f"Unsupported GATT characteristic UUID: {char_uuid}")

    async def start_notify(self, char_uuid: str, callback: NotificationCallback) -> None:
        if not self.is_connected():
            raise ConnectionError("Cannot subscribe to notifications while disconnected")
        if char_uuid in self._notify_tasks:
            return

        async def _emitter() -> None:
            try:
                while self.is_connected():
                    payload = await self.read_characteristic(char_uuid)
                    callback(char_uuid, bytearray(payload))
                    await asyncio.sleep(self._notify_interval)
            except asyncio.CancelledError:
                return

        self._notify_tasks[char_uuid] = asyncio.create_task(_emitter())

    async def stop_notify(self, char_uuid: str) -> None:
        task = self._notify_tasks.pop(char_uuid, None)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    def _next_bpm(self) -> int:
        delta = self._rng.randint(-3, 4)
        return max(48, min(185, self._base_heart_rate + delta))


class BleakBLETransport(BLETransport):
    """Real Bluetooth Low Energy transport powered by the `bleak` library."""

    def __init__(self) -> None:
        try:
            import bleak  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "The 'bleak' package is required for real Bluetooth hardware. "
                "Install it with `pip install bleak` or run with `--simulate`."
            ) from exc
        self._bleak = bleak
        self._client = None

    async def scan(self, timeout: float = 5.0) -> List[SmartwatchDevice]:
        discovered = await self._bleak.BleakScanner.discover(timeout=timeout, return_adv=True)
        devices: List[SmartwatchDevice] = []
        for device, adv_data in discovered.values():
            name = device.name or adv_data.local_name or "Unknown BLE Device"
            devices.append(
                SmartwatchDevice(
                    name=name,
                    address=device.address,
                    rssi=adv_data.rssi if adv_data.rssi is not None else -100,
                    service_uuids=list(adv_data.service_uuids or []),
                )
            )
        return devices

    async def connect(self, address: str, timeout: float = 10.0) -> None:
        self._client = self._bleak.BleakClient(address, timeout=timeout)
        await self._client.connect()

    async def disconnect(self) -> None:
        if self._client is not None and self._client.is_connected:
            await self._client.disconnect()
        self._client = None

    def is_connected(self) -> bool:
        return self._client is not None and bool(self._client.is_connected)

    async def read_characteristic(self, char_uuid: str) -> bytes:
        if not self.is_connected() or self._client is None:
            raise ConnectionError("Cannot read characteristic: smartwatch is disconnected")
        data = await self._client.read_gatt_char(char_uuid)
        return bytes(data)

    async def start_notify(self, char_uuid: str, callback: NotificationCallback) -> None:
        if not self.is_connected() or self._client is None:
            raise ConnectionError("Cannot start notifications: smartwatch is disconnected")

        def _wrapper(_sender: object, data: bytearray) -> None:
            callback(char_uuid, data)

        await self._client.start_notify(char_uuid, _wrapper)

    async def stop_notify(self, char_uuid: str) -> None:
        if self._client is not None and self._client.is_connected:
            await self._client.stop_notify(char_uuid)
