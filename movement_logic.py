import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import pyautogui
import serial

from grid_utils import build_grid_points

PATH_MODES = frozenset({"row_major", "snake_rows"})
from z_stack import capture_z_stack


# Set clicks
DEFAULT_CAPTURE_REGION = (144, 60, 960, 960)
AUTOFOCUS_BUTTON_XY = (98, 1139)
AUTOFOCUS_CONFIRM_BUTTON_XY = (693, 755)
HIDE_CURSOR_POS = (1249, 1066)




@dataclass
class ScanConfig:
    n: int
    m: int
    field_steps_x: int
    field_steps_y: int
    spacing: int
    step_delay: int
    baud: int
    timeout_s: float
    dwell: float
    com_port: str
    matrix_cells: list[list[dict[str, Any]]] | None = None
    illumination_enabled: bool = False
    illumination_on_s: float = 0.2
    illumination_off_s: float = 1.0
    illumination_callback: Callable[[float, float, float], None] | None = None
    screenshot_enabled: bool = False
    screenshot_dir: str = ""
    autofocus_enabled: bool = True
    autofocus_delay_s: float = 5.0
    z_stack_enabled: bool = False
    z_stack_screenshots: int = 1
    z_stack_step_mcm: float = 1
    path_mode: str = "row_major"


def validate_scan_settings(cfg: ScanConfig):
    if not cfg.com_port:
        return False, "COM port cannot be empty"
    if cfg.n <= 0 or cfg.m <= 0:
        return False, "N and M must be positive integers"
    if cfg.timeout_s <= 0:
        return False, "Command timeout must be > 0"
    if cfg.dwell < 0:
        return False, "Dwell delay must be >= 0"
    if cfg.illumination_on_s < 0:
        return False, "Illumination ON time must be >= 0"
    if cfg.illumination_off_s < 0:
        return False, "Illumination interval must be >= 0"
    if cfg.illumination_enabled:
        if not cfg.matrix_cells:
            return False, "Matrix values are required when illumination is enabled"
        if len(cfg.matrix_cells) != cfg.m or any(len(row) != cfg.n for row in cfg.matrix_cells):
            return False, "Matrix dimensions must match N and M when illumination is enabled"
        for r, row in enumerate(cfg.matrix_cells):
            for c, cell in enumerate(row):
                power = cell.get("power_percent")
                if power is None:
                    return False, f"Cell R{r}C{c} has no power value"
                if not (10.0 <= float(power) <= 100.0):
                    return False, f"Cell R{r}C{c} power must be between 10% and 100%"

    if cfg.field_steps_x <= 0 or cfg.field_steps_y <= 0:
        return False, "fieldStepsX and fieldStepsY must be positive integers"

    if cfg.field_steps_x >= 750 or cfg.field_steps_y >= 750:
        return False, "fieldStepsX or fieldStepsY are bigger then 750"

    if cfg.spacing <= 0:
        return False, "Spacing cannot be less or equal to 0"
    if cfg.path_mode not in PATH_MODES:
        return False, f"path_mode must be one of: {', '.join(sorted(PATH_MODES))}"
    if cfg.step_delay < 250:
        return False, "stepDelay must be at least 250 microseconds for proper operation"
    if cfg.screenshot_enabled and not cfg.screenshot_dir:
        return False, "Screenshot folder cannot be empty when screenshots are enabled"
    if cfg.z_stack_enabled and not cfg.screenshot_enabled:
        return False, "Enable screenshots to use Z-stack capture"
    if cfg.z_stack_enabled and cfg.autofocus_enabled:
        return False, "Autofocus and Z-stack cannot be enabled at the same time"
    if cfg.autofocus_delay_s < 0:
        return False, "Autofocus delay must be >= 0"
    if cfg.z_stack_screenshots < 1:
        return False, "Z-stack photo count must be at least 1"
    if cfg.z_stack_step_mcm < 0.01:
        return False, "Z-stack step must be at least 0.01 mcm"
    if cfg.z_stack_step_mcm > 100:
        return False, "Z-stack step cannot be greater than 100 mcm"

    # Check if the matrix with the current spacing will not go out of field_steps bounds
    total_matrix_width = (cfg.n - 1) * cfg.spacing
    total_matrix_height = (cfg.m - 1) * cfg.spacing
    if total_matrix_width >= cfg.field_steps_x * 2:
        return False, f"Matrix width ({total_matrix_width}) exceeds or matches X field size ({cfg.field_steps_x * 2})"
    if total_matrix_height >= cfg.field_steps_y * 2:
        return False, f"Matrix height ({total_matrix_height}) exceeds or matches Y field size ({cfg.field_steps_y * 2})"
    
    return True, ""


class SerialMotorController:
    def __init__(self, log_cb, status_cb, stop_event):
        self.serial_conn = None
        self.log_cb = log_cb
        self.status_cb = status_cb
        self.stop_event = stop_event

    def open(self, port, baud):
        self.serial_conn = serial.Serial(port, baud, timeout=0.2)
        time.sleep(2.0)
        self._drain_serial(timeout_s=0.4)
        self.log_cb(f"Connected to {port} @ {baud}")

    def close(self):
        if self.serial_conn is not None:
            try:
                if self.serial_conn.is_open:
                    self.serial_conn.close()
                    self.log_cb("Serial closed")
            finally:
                self.serial_conn = None

    def _drain_serial(self, timeout_s=0.2):
        if self.serial_conn is None:
            return
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            line = self.serial_conn.readline().decode(errors="replace").strip()
            if line:
                self.log_cb(f"[BOOT] {line}")

    def send_command_wait_done(self, command, timeout_s):
        if self.serial_conn is None:
            raise RuntimeError("Serial is not connected")
        self.serial_conn.write((command + "\n").encode())
        self.log_cb(f"> {command}")
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if self.stop_event.is_set():
                raise RuntimeError("Stopped by user")
            line = self.serial_conn.readline().decode(errors="replace").strip()
            if not line:
                continue
            self.log_cb(f"< {line}")
            upper_line = line.upper()
            if "ERR INDEX" in upper_line:
                raise RuntimeError(f"Arduino rejected index for command: {command}")
            if "DONE" in upper_line:
                return line
        raise TimeoutError(f"Timeout waiting for DONE after command: {command}")

    def send_command_collect(self, command, timeout_s):
        if self.serial_conn is None:
            raise RuntimeError("Serial is not connected")
        self.serial_conn.write((command + "\n").encode())
        self.log_cb(f"> {command}")
        deadline = time.time() + timeout_s
        lines = []
        while time.time() < deadline:
            line = self.serial_conn.readline().decode(errors="replace").strip()
            if not line:
                continue
            lines.append(line)
            self.log_cb(f"< {line}")
            upper_line = line.upper()
            upper_command = command.upper().strip()
            if upper_command == "POS" and "POS" in upper_line:
                break
            if upper_command == "HOME" and "HOME SET" in upper_line:
                break
            if upper_command.startswith("EP") and "ENABLE" in upper_line:
                break
            if upper_command.startswith("FS") and "FIELD" in upper_line:
                break
            if upper_command.startswith("SD") and "STEP DELAY" in upper_line:
                break
        return lines

    def sync_field_steps(self, field_steps_x, field_steps_y, timeout_s):
        cmd = f"FS {int(field_steps_x)} {int(field_steps_y)}"
        lines = self.send_command_collect(cmd, timeout_s)
        if lines:
            return lines[-1]
        return ""

    def sync_step_delay(self, step_delay, timeout_s):
        cmd = f"SD {int(step_delay)}"
        lines = self.send_command_collect(cmd, timeout_s)
        if lines:
            return lines[-1]
        return ""

    def run_scan(self, cfg: ScanConfig):
        points = build_grid_points(cfg.n, cfg.m, cfg.spacing, cfg.path_mode)
        total = len(points)
        screenshot_dir = None
        if cfg.screenshot_enabled:
            screenshot_dir = Path(cfg.screenshot_dir).expanduser()
            screenshot_dir.mkdir(parents=True, exist_ok=True)
        self.open(cfg.com_port, cfg.baud)
        try:
            self.sync_field_steps(cfg.field_steps_x, cfg.field_steps_y, cfg.timeout_s)
            self.sync_step_delay(cfg.step_delay, cfg.timeout_s)
            for idx, (r, c, gx, gy) in enumerate(points, start=1):
                if self.stop_event.is_set():
                    raise RuntimeError("Stopped by user")
                self.status_cb(f"Running {idx}/{total} (R{r} C{c} -> GO {gx} {gy})")
                self.send_command_wait_done(f"GO {gx} {gy}", cfg.timeout_s)
                if cfg.illumination_enabled:
                    if not cfg.matrix_cells:
                        raise RuntimeError("Matrix values are required when illumination is enabled")
                    if cfg.illumination_callback is None:
                        raise RuntimeError("Illumination callback is not configured")
                    cell = cfg.matrix_cells[r][c]
                    center_wavelength = float(cell["wavelength"])
                    power_percent = float(cell["power_percent"])
                    self.log_cb(
                        "Laser: "
                        f"wl={center_wavelength:.1f}nm "
                        f"power={power_percent:.1f}% "
                        f"on={cfg.illumination_on_s:.2f}s"
                    )
                    cfg.illumination_callback(center_wavelength, power_percent, cfg.illumination_on_s)
                    self.log_cb("Laser: emission OFF")
                    if cfg.illumination_off_s > 0:
                        self.log_cb(f"Laser: waiting OFF interval {cfg.illumination_off_s:.2f}s")
                        time.sleep(cfg.illumination_off_s)
                if cfg.screenshot_enabled and screenshot_dir is not None:
                    if cfg.autofocus_enabled:
                        pyautogui.click(*AUTOFOCUS_BUTTON_XY)
                        time.sleep(0.1)
                        pyautogui.click(*AUTOFOCUS_CONFIRM_BUTTON_XY)
                        time.sleep(0.1)
                        pyautogui.click(*HIDE_CURSOR_POS)
                        time.sleep(cfg.autofocus_delay_s)
                   

                    time.sleep(0.2)
                    if cfg.z_stack_enabled:
                        capture_z_stack(
                            base_dir=screenshot_dir,
                            tile_index=idx,
                            row=r,
                            col=c,
                            z_screenshots_count=cfg.z_stack_screenshots,
                            z_step_mcm=cfg.z_stack_step_mcm,
                            log_cb=self.log_cb,
                            stop_event=self.stop_event,
                        )
                    else:
                        screenshot_path = screenshot_dir / f"tile_{idx:04d}.png"
                        pyautogui.screenshot(str(screenshot_path), region=DEFAULT_CAPTURE_REGION)
                        self.log_cb(f"Screenshot saved: {screenshot_path}")
                if cfg.dwell > 0 and not cfg.illumination_enabled:
                    time.sleep(cfg.dwell)
            self.log_cb(f"Scan complete: {total} points")
            self.status_cb("Scan complete")
            self.send_command_wait_done("GO 0 0", cfg.timeout_s)
        finally:
            self.close()