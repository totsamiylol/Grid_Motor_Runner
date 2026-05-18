import threading
import time

from nkt_tools.extreme import Extreme
from nkt_tools.varia import Varia


class LaserController:
    def __init__(self, root, log_cb, status_cb):
        self.root = root
        self.log_cb = log_cb
        self.status_cb = status_cb
        self._laser = None
        self._varia = None

    def _ensure_laser_objects_main_thread(self):
        if self._laser is None:
            self._laser = Extreme()
        if self._varia is None:
            self._varia = Varia()

    def _run_on_main_thread_sync(self, fn):
        done = threading.Event()
        result = {"error": None}

        def wrapped():
            try:
                fn()
            except Exception as e:
                result["error"] = e
            finally:
                done.set()

        self.root.after(0, wrapped)
        done.wait()
        if result["error"] is not None:
            raise result["error"]

    def illuminate_once(self, center_wavelength_nm, power_percent, on_time_s):
        def do_illumination():
            self._ensure_laser_objects_main_thread()
            short = round(float(center_wavelength_nm) - 5)
            long = round(float(center_wavelength_nm) + 5)
            self._varia.short_setpoint = short
            self._varia.long_setpoint = long
            self._laser.set_power(float(power_percent))
            self._laser.set_emission(True)

        self._run_on_main_thread_sync(do_illumination)
        if on_time_s > 0:
            time.sleep(on_time_s)
        self._run_on_main_thread_sync(lambda: self._laser.set_emission(False))

    def shutdown(self):
        try:
            if self._laser is not None:
                self._run_on_main_thread_sync(lambda: self._laser.set_emission(False))
        except Exception:
            pass
