import time
from pathlib import Path

import pyautogui


#DEFAULT_CAPTURE_REGION = (4, 60, 1244, 960)
DEFAULT_CAPTURE_REGION = (144, 60, 960, 960)
SET_Z_POSITION_ZERO = (100, 1236)
GO_TO_ABSOLUTE_Z_POSITION = (110, 1170)
CLOSE_ABSOLUTE_Z_POSITION = (296, 1190)
HIDE_CURSOR_POS = (1249, 1066)

def capture_z_stack(
    base_dir: Path,
    tile_index: int,
    row: int,
    col: int,
    z_screenshots_count: int,
    z_step_mcm: float,
    log_cb,
    stop_event,
    click_pause_s: float = 0.05,
):
    """
    Capture one Z-stack sequence for a matrix position.

    Saves one screenshot at the current focus level (z0), then captures the rest
    by repeatedly:
    1) Clicking "set Z position zero"
    2) Clicking "go to absolute Z position"
    3) Pressing Tab
    4) Typing the absolute Z travel value (in mcm)
    5) Pressing Enter

    The application allows at most 100 mcm travel per absolute move, so
    `z_step_mcm` is validated to be <= 100.
    """
    if z_screenshots_count < 1:
        raise ValueError("z_screenshots_count must be at least 1")
    if z_step_mcm < 0.01:
        raise ValueError("z_step_mcm must be at least 1")
    if z_step_mcm > 100:
        raise ValueError("z_step_mcm must be <= 100")

    tile_dir = base_dir / f"tile_{tile_index:04d}"
    tile_dir.mkdir(parents=True, exist_ok=True)

    # Capture the starting plane before any Z movement.
    pyautogui.click(*HIDE_CURSOR_POS)
    z0_path = tile_dir / "z_000.png"
    pyautogui.screenshot(str(z0_path), region=DEFAULT_CAPTURE_REGION)
    log_cb(f"Z-stack screenshot saved: {z0_path}")

    for shot_idx in range(1, z_screenshots_count):
        if stop_event.is_set():
            raise RuntimeError("Stopped by user")
        pyautogui.click(*SET_Z_POSITION_ZERO)
        time.sleep(click_pause_s)

        pyautogui.click(*GO_TO_ABSOLUTE_Z_POSITION)
        time.sleep(click_pause_s)
        pyautogui.press("tab")
        time.sleep(click_pause_s)

        pyautogui.write(str(z_step_mcm))
        pyautogui.press("tab")
        time.sleep(click_pause_s)
        pyautogui.press("enter")
        time.sleep(0.8*z_step_mcm/100)

        pyautogui.moveTo(*CLOSE_ABSOLUTE_Z_POSITION)
        time.sleep(0.05)
        pyautogui.click(*CLOSE_ABSOLUTE_Z_POSITION)
        time.sleep(click_pause_s)

        pyautogui.click(*HIDE_CURSOR_POS)
        time.sleep(click_pause_s)

        z_path = tile_dir / f"z_{shot_idx:03d}.png"
        pyautogui.screenshot(str(z_path), region=DEFAULT_CAPTURE_REGION)
        log_cb(f"Z-stack screenshot saved: {z_path}")

    time.sleep(0.2)
    # Go back to initial position (z0) after capturing all Z-stack screenshots
    for shot_idx in range(1, z_screenshots_count):
        if stop_event.is_set():
            raise RuntimeError("Stopped by user")

        pyautogui.click(*SET_Z_POSITION_ZERO)
        time.sleep(click_pause_s)

        pyautogui.click(*GO_TO_ABSOLUTE_Z_POSITION)
        time.sleep(click_pause_s)
        pyautogui.press("tab")
        time.sleep(click_pause_s)

        pyautogui.write(str(-z_step_mcm))
        pyautogui.press("tab")
        time.sleep(click_pause_s)
        pyautogui.press("enter")
        time.sleep(0.8*z_step_mcm/100)

        pyautogui.moveTo(*CLOSE_ABSOLUTE_Z_POSITION)
        time.sleep(0.05)
        pyautogui.click(*CLOSE_ABSOLUTE_Z_POSITION)
        time.sleep(click_pause_s)

        pyautogui.click(*HIDE_CURSOR_POS)
        time.sleep(click_pause_s)
