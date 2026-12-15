"""Data models and standard BLE GATT UUID definitions for smartwatch communication."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List


class ConnectionState(str, Enum):
    """Represents the lifecycle state of the BLE connection."""

    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    RECONNECTING = "RECONNECTING"
    ERROR = "ERROR"


# Standard Bluetooth SIG 16-bit GATT UUIDs expanded to 128-bit base UUIDs
GATT_UUIDS: Dict[str, str] = {
    "HEART_RATE_SERVICE": "0000180d-0000-1000-8000-00805f9b34fb",
    "HEART_RATE_MEASUREMENT": "00002a37-0000-1000-8000-00805f9b34fb",
    "BATTERY_SERVICE": "0000180f-0000-1000-8000-00805f9b34fb",
    "BATTERY_LEVEL": "00002a19-0000-1000-8000-00805f9b34fb",
    "DEVICE_INFO_SERVICE": "0000180a-0000-1000-8000-00805f9b34fb",
    "MANUFACTURER_NAME": "00002a29-0000-1000-8000-00805f9b34fb",
    "MODEL_NUMBER": "00002a24-0000-1000-8000-00805f9b34fb",
    "FIRMWARE_REVISION": "00002a26-0000-1000-8000-00805f9b34fb",
    "CURRENT_TIME_SERVICE": "00001805-0000-1000-8000-00805f9b34fb",
    "CURRENT_TIME": "00002a2b-0000-1000-8000-00805f9b34fb",
    "FITNESS_SERVICE": "00001814-0000-1000-8000-00805f9b34fb",
    "STEP_COUNT": "00002a53-0000-1000-8000-00805f9b34fb",
}


@dataclass(frozen=True)
class SmartwatchDevice:
    """Represents a discovered BLE smartwatch peripheral."""

    name: str
    address: str
    rssi: int = -60
    service_uuids: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class DeviceInfo:
    """Static device metadata retrieved from GATT Device Information Service."""

    manufacturer: str
    model_number: str
    firmware_revision: str


@dataclass(frozen=True)
class HeartRateReading:
    """Single heart-rate measurement parsed from GATT 0x2A37 payload."""

    bpm: int
    sensor_contact: bool = True
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass(frozen=True)
class SmartwatchSnapshot:
    """Complete telemetry snapshot retrieved from a connected smartwatch."""

    device: SmartwatchDevice
    device_info: DeviceInfo
    battery_level: int
    heart_rate_bpm: int
    step_count: int
    watch_time: str
    retrieved_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> Dict[str, object]:
        """Serialize snapshot to a JSON-friendly dictionary."""
        return {
            "device": {
                "name": self.device.name,
                "address": self.device.address,
                "rssi": self.device.rssi,
            },
            "device_info": {
                "manufacturer": self.device_info.manufacturer,
                "model_number": self.device_info.model_number,
                "firmware_revision": self.device_info.firmware_revision,
            },
            "telemetry": {
                "battery_level_percent": self.battery_level,
                "heart_rate_bpm": self.heart_rate_bpm,
                "step_count": self.step_count,
                "watch_time": self.watch_time,
            },
            "retrieved_at": self.retrieved_at.isoformat(),
        }
