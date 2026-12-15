# Smartwatch BLE Communication App

A cross-platform Python application that discovers, connects to, and retrieves real-time telemetry from smartwatches over **Bluetooth Low Energy (BLE)** using standard **GATT** profiles.

Includes both:
- **Real BLE Support** via [`bleak`](https://github.com/hbldh/bleak) (Windows, macOS, Linux)
- **Built-in BLE Smartwatch Simulator** for hardware-free testing and demonstration

---

## Project Structure

```text
smartwatch-ble-app/
├── PLAN.md                      # Step 1: Architecture & BLE connection plan
├── README.md                    # Project documentation & usage guide
├── requirements.txt             # Python dependencies (bleak, pytest)
├── .gitignore
├── smartwatch_ble/
│   ├── __init__.py
│   ├── models.py                # GATT UUIDs, ConnectionState, data models
│   ├── transport.py             # BLETransport ABC, SimulatedBLETransport, BleakBLETransport
│   ├── client.py                # SmartwatchBLEClient (connect, auto-reconnect, GATT reads)
│   └── app.py                   # CLI application & live smartwatch dashboard
└── tests/
    └── test_smartwatch_ble.py   # Automated unit & integration tests
```

---

## Features

1. **BLE Device Discovery**: Scans for nearby smartwatches advertising Heart Rate (`0x180D`) or Smartwatch names.
2. **Reliable Connection Management**:
   - Explicit connection state machine (`DISCONNECTED`, `CONNECTING`, `CONNECTED`, `RECONNECTING`, `ERROR`)
   - Exponential-backoff auto-reconnection on unexpected link drops
   - Clean GATT notification teardown on disconnect
3. **Smartwatch Information Retrieval**:
   - **Device Information (`0x180A`)**: Manufacturer, Model, Firmware Revision
   - **Battery Service (`0x180F`)**: Battery percentage (`0x2A19`)
   - **Heart Rate Service (`0x180D`)**: Instant read & live BPM notifications (`0x2A37`)
   - **Activity / Steps (`0x1814`)**: Daily step count (`0x2A53`)
   - **Current Time (`0x1805`)**: Watch clock (`0x2A2B`)
4. **CLI & JSON Output**: Human-readable terminal dashboard or `--json` output.

---

## Quick Start

### 1. Run in Simulator Mode (No Hardware Required)
```bash
python3 -m smartwatch_ble.app --simulate
```

Stream live heart-rate updates for 3 seconds:
```bash
python3 -m smartwatch_ble.app --simulate --live 3
```

Export retrieved smartwatch data as JSON:
```bash
python3 -m smartwatch_ble.app --simulate --json
```

### 2. Run with a Real BLE Smartwatch
Install dependencies first:
```bash
pip install -r requirements.txt
```

Scan and connect to a real smartwatch:
```bash
python3 -m smartwatch_ble.app --scan
python3 -m smartwatch_ble.app --address AA:BB:CC:DD:EE:FF
```

---

## Running Tests

Run the full automated test suite with Python's built-in `unittest` (or `pytest`):

```bash
python3 -m unittest discover -s tests -v
```
Or with `pytest`:
```bash
pytest -v
```
