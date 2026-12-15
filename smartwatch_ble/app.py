"""CLI application for connecting to a smartwatch via BLE and displaying retrieved data."""

import argparse
import asyncio
import json
from typing import List, Optional

from .client import SmartwatchBLEClient
from .models import HeartRateReading, SmartwatchDevice, SmartwatchSnapshot
from .transport import BleakBLETransport, BLETransport, SimulatedBLETransport


def format_snapshot(snapshot: SmartwatchSnapshot) -> str:
    """Format smartwatch telemetry for terminal display."""
    lines = [
        "=== Smartwatch Telemetry ===",
        f"Device       : {snapshot.device.name} ({snapshot.device.address})",
        f"Signal (RSSI): {snapshot.device.rssi} dBm",
        f"Manufacturer : {snapshot.device_info.manufacturer}",
        f"Model        : {snapshot.device_info.model_number}",
        f"Firmware     : {snapshot.device_info.firmware_revision}",
        f"Battery      : {snapshot.battery_level}%",
        f"Heart Rate   : {snapshot.heart_rate_bpm} BPM",
        f"Steps        : {snapshot.step_count:,}",
        f"Watch Time   : {snapshot.watch_time}",
        "============================",
    ]
    return "\n".join(lines)


async def run_app(
    simulate: bool = False,
    scan_only: bool = False,
    address: Optional[str] = None,
    name_filter: Optional[str] = None,
    live_seconds: float = 0.0,
    as_json: bool = False,
) -> int:
    """Execute the smartwatch BLE workflow."""
    transport: BLETransport = SimulatedBLETransport() if simulate else BleakBLETransport()
    client = SmartwatchBLEClient(transport)

    devices: List[SmartwatchDevice] = await client.scan_smartwatches(
        timeout=3.0,
        name_filter=name_filter,
    )
    if not devices:
        print("No smartwatches found.")
        return 1

    if scan_only:
        if as_json:
            print(json.dumps([{"name": d.name, "address": d.address, "rssi": d.rssi} for d in devices], indent=2))
        else:
            print("Discovered Smartwatches:")
            for dev in devices:
                print(f"  - {dev.name} [{dev.address}] (RSSI: {dev.rssi} dBm)")
        return 0

    target = devices[0]
    if address:
        matched = [d for d in devices if d.address.lower() == address.lower()]
        if not matched:
            print(f"Smartwatch {address} not found.")
            return 1
        target = matched[0]

    await client.connect(target)
    try:
        snapshot = await client.fetch_snapshot()
        if as_json:
            print(json.dumps(snapshot.to_dict(), indent=2))
        else:
            print(format_snapshot(snapshot))

        if live_seconds > 0:
            if not as_json:
                print(f"\nStreaming live heart rate for {live_seconds:.1f}s...")

            def _on_hr(reading: HeartRateReading) -> None:
                if not as_json:
                    print(f"  [LIVE HR] {reading.bpm} BPM (contact={reading.sensor_contact})")

            await client.subscribe_heart_rate(_on_hr)
            await asyncio.sleep(live_seconds)
            await client.unsubscribe_heart_rate()
    finally:
        await client.disconnect()

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Connect to a smartwatch over Bluetooth Low Energy (BLE) and retrieve telemetry."
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Use the built-in BLE smartwatch simulator instead of physical Bluetooth hardware.",
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="Scan for nearby smartwatches and exit.",
    )
    parser.add_argument(
        "--address",
        type=str,
        default=None,
        help="Target smartwatch BLE MAC/UUID address.",
    )
    parser.add_argument(
        "--filter",
        type=str,
        default=None,
        help="Filter discovered devices by name substring.",
    )
    parser.add_argument(
        "--live",
        type=float,
        default=0.0,
        help="Stream live heart-rate notifications for N seconds.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output retrieved smartwatch data as JSON.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return asyncio.run(
        run_app(
            simulate=args.simulate,
            scan_only=args.scan,
            address=args.address,
            name_filter=args.filter,
            live_seconds=args.live,
            as_json=args.json,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
