"""Desktop GUI for connecting to real or simulated BLE smartwatches."""

import asyncio
import threading
import tkinter as tk
from tkinter import ttk
from typing import Dict, List, Optional, Tuple

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from smartwatch_ble.client import SmartwatchBLEClient
from smartwatch_ble.models import (
    ConnectionState,
    DeviceInfo,
    HeartRateReading,
    SmartwatchDevice,
    SmartwatchSnapshot,
)
from smartwatch_ble.transport import BleakBLETransport, BLETransport, SimulatedBLETransport


class SmartwatchGUI:
    """Tkinter-based smartwatch BLE dashboard supporting both Real BLE and Simulator."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Smartwatch BLE Monitor")
        self.root.geometry("560x580")
        self.root.configure(bg="#0f172a")
        self.root.resizable(False, False)

        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

        self._client: Optional[SmartwatchBLEClient] = None
        # Each entry: (SmartwatchDevice, is_simulated)
        self._devices: List[Tuple[SmartwatchDevice, bool]] = []
        self._include_sim = tk.BooleanVar(value=True)
        self._include_real = tk.BooleanVar(value=True)

        self._build_ui()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _build_ui(self) -> None:
        pad = {"padx": 16, "pady": 8}

        # Header
        header = tk.Frame(self.root, bg="#0f172a")
        header.pack(fill="x", padx=16, pady=(16, 8))

        tk.Label(
            header,
            text="Smartwatch BLE Monitor",
            font=("Segoe UI", 16, "bold"),
            fg="#f8fafc",
            bg="#0f172a",
        ).pack(side="left")

        self.status_badge = tk.Label(
            header,
            text="DISCONNECTED",
            font=("Segoe UI", 9, "bold"),
            fg="#0f172a",
            bg="#94a3b8",
            padx=10,
            pady=3,
        )
        self.status_badge.pack(side="right")

        # Controls card
        ctrl = tk.Frame(
            self.root,
            bg="#1e293b",
            bd=0,
            highlightthickness=1,
            highlightbackground="#334155",
        )
        ctrl.pack(fill="x", **pad)

        top_row = tk.Frame(ctrl, bg="#1e293b")
        top_row.pack(fill="x", padx=12, pady=(10, 6))

        tk.Checkbutton(
            top_row,
            text="Real Bluetooth",
            variable=self._include_real,
            fg="#e2e8f0",
            bg="#1e293b",
            selectcolor="#0f172a",
            activebackground="#1e293b",
            activeforeground="#f8fafc",
            font=("Segoe UI", 10),
        ).pack(side="left", padx=(0, 10))

        tk.Checkbutton(
            top_row,
            text="Simulator Watches",
            variable=self._include_sim,
            fg="#e2e8f0",
            bg="#1e293b",
            selectcolor="#0f172a",
            activebackground="#1e293b",
            activeforeground="#f8fafc",
            font=("Segoe UI", 10),
        ).pack(side="left")

        self.scan_btn = tk.Button(
            top_row,
            text="Scan Devices",
            command=self._on_scan,
            bg="#3b82f6",
            fg="#ffffff",
            activebackground="#2563eb",
            relief="flat",
            padx=12,
            pady=4,
            font=("Segoe UI", 10, "bold"),
        )
        self.scan_btn.pack(side="right")

        dev_row = tk.Frame(ctrl, bg="#1e293b")
        dev_row.pack(fill="x", padx=12, pady=(4, 12))

        self.device_var = tk.StringVar(value="Click 'Scan Devices' to find smartwatches")
        self.device_combo = ttk.Combobox(
            dev_row,
            textvariable=self.device_var,
            state="readonly",
            width=38,
        )
        self.device_combo.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.connect_btn = tk.Button(
            dev_row,
            text="Connect",
            command=self._on_connect_toggle,
            bg="#10b981",
            fg="#ffffff",
            activebackground="#059669",
            relief="flat",
            padx=14,
            pady=4,
            font=("Segoe UI", 10, "bold"),
            state="disabled",
        )
        self.connect_btn.pack(side="right")

        # Telemetry metrics grid
        grid = tk.Frame(self.root, bg="#0f172a")
        grid.pack(fill="both", expand=True, padx=16, pady=8)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        self.hr_val = self._make_metric_card(grid, 0, 0, "HEART RATE", "-- BPM", "#f43f5e")
        self.bat_val = self._make_metric_card(grid, 0, 1, "BATTERY", "-- %", "#22c55e")
        self.steps_val = self._make_metric_card(grid, 1, 0, "STEPS", "--", "#38bdf8")
        self.time_val = self._make_metric_card(grid, 1, 1, "WATCH TIME", "--", "#eab308")

        # Device info footer card
        info = tk.Frame(self.root, bg="#1e293b", highlightthickness=1, highlightbackground="#334155")
        info.pack(fill="x", padx=16, pady=(4, 16))

        tk.Label(
            info,
            text="DEVICE INFORMATION",
            font=("Segoe UI", 9, "bold"),
            fg="#94a3b8",
            bg="#1e293b",
        ).pack(anchor="w", padx=12, pady=(10, 4))

        self.info_label = tk.Label(
            info,
            text="Manufacturer: --   |   Model: --   |   Firmware: --",
            font=("Segoe UI", 10),
            fg="#e2e8f0",
            bg="#1e293b",
            justify="left",
        )
        self.info_label.pack(anchor="w", padx=12, pady=(0, 12))

    def _make_metric_card(
        self,
        parent: tk.Frame,
        row: int,
        col: int,
        title: str,
        default: str,
        accent: str,
    ) -> tk.Label:
        card = tk.Frame(
            parent,
            bg="#1e293b",
            highlightthickness=1,
            highlightbackground="#334155",
        )
        card.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)

        tk.Label(
            card,
            text=title,
            font=("Segoe UI", 9, "bold"),
            fg="#94a3b8",
            bg="#1e293b",
        ).pack(anchor="w", padx=14, pady=(12, 4))

        val = tk.Label(
            card,
            text=default,
            font=("Segoe UI", 20, "bold"),
            fg=accent,
            bg="#1e293b",
        )
        val.pack(anchor="w", padx=14, pady=(0, 14))
        return val

    def _set_status(self, text: str, color: str) -> None:
        self.status_badge.configure(text=text, bg=color)

    def _on_scan(self) -> None:
        if not self._include_real.get() and not self._include_sim.get():
            self._set_status("SELECT A MODE", "#f59e0b")
            return
        self.scan_btn.configure(state="disabled", text="Scanning...")

        async def _scan() -> None:
            found: List[Tuple[SmartwatchDevice, bool]] = []
            real_note = ""

            if self._include_real.get():
                try:
                    real_transport = BleakBLETransport()
                    real_client = SmartwatchBLEClient(real_transport)
                    real_devices = await real_client.scan_smartwatches(timeout=3.0)
                    for dev in real_devices:
                        found.append((dev, False))
                except Exception as exc:
                    real_note = f"Real BLE skipped ({type(exc).__name__})"

            if self._include_sim.get():
                sim_transport = SimulatedBLETransport(notify_interval=1.0)
                sim_client = SmartwatchBLEClient(sim_transport)
                sim_devices = await sim_client.scan_smartwatches(timeout=0.5)
                for dev in sim_devices:
                    found.append((dev, True))

            self.root.after(0, lambda: self._populate_devices(found, real_note))

        asyncio.run_coroutine_threadsafe(_scan(), self._loop)

    def _populate_devices(
        self,
        devices: List[Tuple[SmartwatchDevice, bool]],
        note: str = "",
    ) -> None:
        self._devices = devices
        self.scan_btn.configure(state="normal", text="Scan Devices")
        if not devices:
            self.device_var.set("No smartwatches found")
            self.connect_btn.configure(state="disabled")
            if note:
                self._set_status(note, "#f59e0b")
            return

        labels = [
            f"[{'Sim' if is_sim else 'BLE'}] {d.name} ({d.address}) [{d.rssi} dBm]"
            for d, is_sim in devices
        ]
        self.device_combo["values"] = labels
        self.device_combo.current(0)
        self.connect_btn.configure(state="normal")
        if note:
            self._set_status(note, "#f59e0b")
        else:
            self._set_status("READY", "#38bdf8")

    def _on_connect_toggle(self) -> None:
        if self._client and self._client.state == ConnectionState.CONNECTED:
            asyncio.run_coroutine_threadsafe(self._disconnect_async(), self._loop)
            return

        idx = self.device_combo.current()
        if idx < 0 or idx >= len(self._devices):
            return

        device, is_sim = self._devices[idx]
        self._set_status("CONNECTING...", "#f59e0b")
        asyncio.run_coroutine_threadsafe(self._connect_async(device, is_sim), self._loop)

    async def _connect_async(self, device: SmartwatchDevice, is_sim: bool) -> None:
        try:
            transport: BLETransport = (
                SimulatedBLETransport(notify_interval=1.0) if is_sim else BleakBLETransport()
            )
            self._client = SmartwatchBLEClient(transport)
            await self._client.connect(device)

            if is_sim:
                snapshot = await self._client.fetch_snapshot()
                self.root.after(0, lambda: self._on_connected_ui(snapshot))
                await self._client.subscribe_heart_rate(self._on_hr_reading)
            else:
                # Real smartwatches may expose only a subset of standard GATT characteristics
                data = await self._read_partial_real_watch(self._client)
                self.root.after(0, lambda: self._on_connected_partial_ui(device, data))
                try:
                    await self._client.subscribe_heart_rate(self._on_hr_reading)
                except Exception:
                    pass
        except Exception as exc:
            self.root.after(0, lambda: self._set_status(f"ERROR: {exc}", "#ef4444"))

    async def _read_partial_real_watch(self, client: SmartwatchBLEClient) -> Dict[str, str]:
        result: Dict[str, str] = {}
        try:
            info: DeviceInfo = await client.read_device_info()
            result["manufacturer"] = info.manufacturer
            result["model"] = info.model_number
            result["firmware"] = info.firmware_revision
        except Exception:
            result["manufacturer"] = "N/A"
            result["model"] = "N/A"
            result["firmware"] = "N/A"

        try:
            result["battery"] = f"{await client.read_battery_level()} %"
        except Exception:
            result["battery"] = "N/A"

        try:
            hr = await client.read_heart_rate()
            result["hr"] = f"{hr.bpm} BPM"
        except Exception:
            result["hr"] = "N/A"

        try:
            result["steps"] = f"{await client.read_step_count():,}"
        except Exception:
            result["steps"] = "N/A"

        try:
            wt = await client.read_watch_time()
            result["time"] = wt.split(" ")[1] if " " in wt else wt
        except Exception:
            result["time"] = "N/A"

        return result

    async def _disconnect_async(self) -> None:
        if self._client is not None:
            await self._client.disconnect()
        self.root.after(0, self._on_disconnected_ui)

    def _on_connected_ui(self, snap: SmartwatchSnapshot) -> None:
        self._set_status("CONNECTED", "#22c55e")
        self.connect_btn.configure(text="Disconnect", bg="#ef4444")
        self.hr_val.configure(text=f"{snap.heart_rate_bpm} BPM")
        self.bat_val.configure(text=f"{snap.battery_level} %")
        self.steps_val.configure(text=f"{snap.step_count:,}")
        short_time = snap.watch_time.split(" ")[1] if " " in snap.watch_time else snap.watch_time
        self.time_val.configure(text=short_time)
        self.info_label.configure(
            text=(
                f"Manufacturer: {snap.device_info.manufacturer}   |   "
                f"Model: {snap.device_info.model_number}   |   "
                f"Firmware: {snap.device_info.firmware_revision}"
            )
        )

    def _on_connected_partial_ui(self, _device: SmartwatchDevice, data: Dict[str, str]) -> None:
        self._set_status("CONNECTED (BLE)", "#22c55e")
        self.connect_btn.configure(text="Disconnect", bg="#ef4444")
        self.hr_val.configure(text=data.get("hr", "N/A"))
        self.bat_val.configure(text=data.get("battery", "N/A"))
        self.steps_val.configure(text=data.get("steps", "N/A"))
        self.time_val.configure(text=data.get("time", "N/A"))
        self.info_label.configure(
            text=(
                f"Manufacturer: {data.get('manufacturer', 'N/A')}   |   "
                f"Model: {data.get('model', 'N/A')}   |   "
                f"Firmware: {data.get('firmware', 'N/A')}"
            )
        )

    def _on_disconnected_ui(self) -> None:
        self._set_status("DISCONNECTED", "#94a3b8")
        self.connect_btn.configure(text="Connect", bg="#10b981")

    def _on_hr_reading(self, reading: HeartRateReading) -> None:
        self.root.after(0, lambda: self.hr_val.configure(text=f"{reading.bpm} BPM"))


def main() -> None:
    root = tk.Tk()
    SmartwatchGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()