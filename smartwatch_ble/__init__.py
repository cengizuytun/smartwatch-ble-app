"""Smartwatch Bluetooth Low Energy (BLE) communication package."""

from .client import SmartwatchBLEClient
from .models import (
    ConnectionState,
    DeviceInfo,
    GATT_UUIDS,
    HeartRateReading,
    SmartwatchDevice,
    SmartwatchSnapshot,
)
from .transport import BleakBLETransport, BLETransport, SimulatedBLETransport

__all__ = [
    "BLETransport",
    "BleakBLETransport",
    "ConnectionState",
    "DeviceInfo",
    "GATT_UUIDS",
    "HeartRateReading",
    "SimulatedBLETransport",
    "SmartwatchBLEClient",
    "SmartwatchDevice",
    "SmartwatchSnapshot",
]
