# Smartwatch Bluetooth Communication — Application Plan

## 1. Objective
Design and implement an application that discovers, connects to, and maintains a reliable Bluetooth Low Energy (BLE) connection with a smartwatch, then retrieves and displays key device and health telemetry.

---

## 2. Bluetooth Architecture & Protocol Stack

Smartwatches communicate over **Bluetooth Low Energy (BLE)** using the **Generic Attribute Profile (GATT)** on top of the **Generic Access Profile (GAP)**:

- **GAP (Discovery & Connection)**: The smartwatch acts as a *BLE Peripheral* advertising its name and supported service UUIDs. The application acts as a *BLE Central* scanning for peripherals and initiating connections.
- **GATT (Data Exchange)**: Once connected, data is organized into **Services** and **Characteristics** identified by 16-bit/128-bit UUIDs:

| Standard GATT Service | Service UUID | Characteristic | Characteristic UUID | Access | Data Format |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Heart Rate** | `0x180D` | Heart Rate Measurement | `0x2A37` | Notify | Flags + uint8/uint16 BPM |
| **Battery Service** | `0x180F` | Battery Level | `0x2A19` | Read / Notify | uint8 (0–100%) |
| **Device Information** | `0x180A` | Manufacturer Name | `0x2A29` | Read | UTF-8 string |
| **Device Information** | `0x180A` | Model Number | `0x2A24` | Read | UTF-8 string |
| **Device Information** | `0x180A` | Firmware Revision | `0x2A26` | Read | UTF-8 string |
| **Current Time** | `0x1805` | Current Time | `0x2A2B` | Read | 10-byte timestamp |
| **Fitness / Activity** | `0x1814` *(RSC)* | Step Count *(App-mapped)* | `0x2A53` | Read / Notify | uint32 step count |

---

## 3. Connection Establishment & Support Strategy

### 3.1 Connection Lifecycle
```mermaid
sequenceDiagram
    participant App as SmartwatchBLEClient
    participant BLE as BLE Transport (Bleak / Simulator)
    participant Watch as Smartwatch (GATT Server)

    App->>BLE: 1. scan(timeout=5s, filter_service=0x180D)
    BLE-->>App: Discovered SmartwatchDevice list
    App->>BLE: 2. connect(device_address)
    BLE->>Watch: GAP Connect Request
    Watch-->>BLE: Connection Accepted + GATT Service Discovery
    BLE-->>App: Connected (state = CONNECTED)
    App->>BLE: 3. read_characteristic(Battery, DeviceInfo, Steps)
    BLE-->>App: Raw GATT bytes -> Parsed Models
    App->>BLE: 4. start_notify(HeartRate 0x2A37, callback)
    Watch-->>App: Live Heart Rate Notifications (BPM)
    App->>BLE: 5. disconnect()
    BLE-->>App: Disconnected (state = DISCONNECTED)
```

### 3.2 How the Application Supports & Maintains the Connection
1. **State Machine (`ConnectionState`)**: Tracks `DISCONNECTED`, `CONNECTING`, `CONNECTED`, `RECONNECTING`, and `ERROR` states so the UI/CLI always knows the exact link status.
2. **Timeout & Retry Guard**: Connection attempts enforce a configurable timeout (`connect_timeout`) and catch transport-level errors cleanly.
3. **Automatic Reconnection (Exponential Backoff)**: If the BLE link drops unexpectedly (e.g., watch moves out of range), the client transitions to `RECONNECTING` and retries up to `max_reconnect_attempts` times with exponential backoff (`base_delay * 2^attempt`).
4. **Notification Subscription Management**: Active GATT notifications (such as continuous Heart Rate monitoring) are tracked and cleanly unsubscribed before disconnecting, and re-subscribed upon reconnection.
5. **Hardware-Independent Transport Abstraction (`BLETransport`)**:
   - `BleakBLETransport`: Uses the cross-platform `bleak` library (Windows WinRT, macOS CoreBluetooth, Linux BlueZ) for real smartwatches.
   - `SimulatedBLETransport`: Emulates a realistic BLE GATT smartwatch in software so every feature and test can run deterministically without physical hardware.

---

## 4. Information Retrieval & Application Exposure
Once connected, `SmartwatchBLEClient.fetch_snapshot()` aggregates:
- **Device Metadata**: Manufacturer, model, firmware version, BLE address, RSSI signal strength.
- **Battery Status**: Current battery percentage (`0–100%`).
- **Health & Activity Metrics**: Current heart rate (BPM), live heart-rate stream via callback, and daily step count.
- **Clock Sync**: Watch current timestamp.

The CLI application (`smartwatch_ble/app.py`) exposes this data in both **human-readable dashboard format** and **JSON output (`--json`)** for downstream integration.

---

## 5. Verification & Testing Plan
Automated tests (`tests/test_smartwatch_ble.py`) verify:
1. **Discovery**: Scanning returns matching smartwatch devices and filters by name/RSSI.
2. **Connection Lifecycle**: Connecting updates state to `CONNECTED`; disconnecting returns to `DISCONNECTED`.
3. **Auto-Reconnect**: Simulated link drops trigger automatic reconnection and restore data access.
4. **Information Retrieval**: Battery, device info, step count, and heart rate values are accurately parsed from GATT byte payloads.
5. **Live Notifications**: Subscribing to `0x2A37` delivers real-time heart-rate updates to registered callbacks.
6. **Error Handling**: Attempting to read while disconnected raises a clear `ConnectionError`.
