import json
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from grid_utils import linspace
from laser import LaserController
from movement_logic import ScanConfig, SerialMotorController, validate_scan_settings

_PATH_MODE_TO_LABEL = {"row_major": "Row by row", "snake_rows": "AFM (snake by rows)"}
_PATH_LABEL_TO_MODE = {v: k for k, v in _PATH_MODE_TO_LABEL.items()}


class GridMotorRunnerGUI:
    DEFAULTS = {
        "n": 3,
        "m": 5,
        "power_min": 30.0,
        "power_max": 80.0,
        "wl_min": 400.0,
        "wl_max": 600.0,
        "interval": 1.0,
        "illumination_enabled": False,
        "illumination_on_s": 0.2,
        "disable_individual": False,
        "skip_matrix_render": False,
        "com_port": "COM4",
        "baud": 115200,
        "cmd_timeout": 5.0,
        "dwell": 0.2,
        "field_steps_x": 700,
        "field_steps_y": 700,
        "spacing": 100,
        "path_mode": "row_major",
        "take_screenshot": False,
        "autofocus": True,
        "autofocus_delay_s": 5.0,
        "z_stack_enabled": False,
        "z_stack_screenshots": 1,
        "z_stack_step_mcm": 1,
        "screenshot_dir": "",
        "enable_pin": 0,
        "step_delay": 600,
    }

    def __init__(self, root):
        self.root = root
        self.root.title("Grid Motor Runner")
        self.autosave_path = Path(__file__).resolve().parent / "autosave_profile.json"

        _style = ttk.Style()
        _style.configure("Section.TLabel", font=("TkDefaultFont", 9, "bold"))

        self.scan_thread = None
        self.stop_event = threading.Event()
        self.scan_running = False
        self.motor = SerialMotorController(self.ui_log, self.ui_status, self.stop_event)
        self.laser_controller = LaserController(self.root, self.ui_log, self.ui_status)

        self.left_frame = ttk.Frame(root, padding=8)
        self.left_frame.grid(row=0, column=0, sticky="ns")
        self.right_frame = ttk.Frame(root, padding=8)
        self.right_frame.grid(row=0, column=1, sticky="nsew")
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)

        ttk.Label(self.left_frame, text="Columns (N)").grid(row=0, column=0, sticky="w")
        self.n_var = tk.IntVar(value=self.DEFAULTS["n"])
        ttk.Entry(self.left_frame, textvariable=self.n_var, width=10).grid(row=0, column=1, sticky="w")

        ttk.Label(self.left_frame, text="Rows (M)").grid(row=1, column=0, sticky="w")
        self.m_var = tk.IntVar(value=self.DEFAULTS["m"])
        ttk.Entry(self.left_frame, textvariable=self.m_var, width=10).grid(row=1, column=1, sticky="w")

        ttk.Separator(self.left_frame, orient="horizontal").grid(
            row=2, column=0, columnspan=2, pady=6, sticky="ew"
        )

        ttk.Label(self.left_frame, text="Laser settings", style="Section.TLabel").grid(
            row=3, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(self.left_frame, text="Power min (%)").grid(row=4, column=0, sticky="w")
        self.power_min_var = tk.DoubleVar(value=self.DEFAULTS["power_min"])
        ttk.Entry(self.left_frame, textvariable=self.power_min_var, width=12).grid(row=4, column=1, sticky="w")

        ttk.Label(self.left_frame, text="Power max (%)").grid(row=5, column=0, sticky="w")
        self.power_max_var = tk.DoubleVar(value=self.DEFAULTS["power_max"])
        ttk.Entry(self.left_frame, textvariable=self.power_max_var, width=12).grid(row=5, column=1, sticky="w")

        ttk.Label(self.left_frame, text="Wavelength min (nm)").grid(row=6, column=0, sticky="w")
        self.wl_min_var = tk.DoubleVar(value=self.DEFAULTS["wl_min"])
        ttk.Entry(self.left_frame, textvariable=self.wl_min_var, width=12).grid(row=6, column=1, sticky="w")

        ttk.Label(self.left_frame, text="Wavelength max (nm)").grid(row=7, column=0, sticky="w")
        self.wl_max_var = tk.DoubleVar(value=self.DEFAULTS["wl_max"])
        ttk.Entry(self.left_frame, textvariable=self.wl_max_var, width=12).grid(row=7, column=1, sticky="w")

        #ttk.Label(self.left_frame, text="Interval between illuminations (s)").grid(row=7, column=0, sticky="w")
        self.interval_var = tk.DoubleVar(value=self.DEFAULTS["interval"])
        #ttk.Entry(self.left_frame, textvariable=self.interval_var, width=12).grid(row=7, column=1, sticky="w")
        self.illumination_enabled_var = tk.BooleanVar(value=self.DEFAULTS["illumination_enabled"])
        ttk.Checkbutton(
            self.left_frame,
            text="Enable illumination at each position",
            variable=self.illumination_enabled_var,
        ).grid(row=8, column=0, columnspan=2, sticky="w")
        ttk.Label(self.left_frame, text="Illumination ON time (s)").grid(row=9, column=0, sticky="w")
        self.illumination_on_s_var = tk.DoubleVar(value=self.DEFAULTS["illumination_on_s"])
        ttk.Entry(self.left_frame, textvariable=self.illumination_on_s_var, width=12).grid(
            row=9, column=1, sticky="w"
        )

        self.auto_scale_var = tk.BooleanVar(value=False)
        self.disable_individual_var = tk.BooleanVar(value=self.DEFAULTS["disable_individual"])
        #ttk.Checkbutton(
        #    self.left_frame,
        #    text="Disable individual cell inputs (use labels)",
        #    variable=self.disable_individual_var,
        #).grid(row=10, column=0, columnspan=2, sticky="w")

        self.skip_matrix_render_var = tk.BooleanVar(value=self.DEFAULTS["skip_matrix_render"])
        ttk.Checkbutton(
            self.left_frame,
            text="Do not draw matrix (large N×M; use ranges or JSON)",
            variable=self.skip_matrix_render_var,
        ).grid(row=11, column=0, columnspan=2, sticky="w")

        ttk.Button(self.left_frame, text="Generate Grid", command=self.generate_grid).grid(
            row=12, column=0, columnspan=2, pady=(8, 2), sticky="ew"
        )

        ttk.Separator(self.left_frame, orient="horizontal").grid(
            row=13, column=0, columnspan=2, pady=6, sticky="ew"
        )
        ttk.Label(self.left_frame, text="Motor Settings", style="Section.TLabel").grid(
            row=14, column=0, columnspan=2, sticky="w"
        )

        ttk.Label(self.left_frame, text="COM port").grid(row=15, column=0, sticky="w")
        self.com_port_var = tk.StringVar(value=self.DEFAULTS["com_port"])
        ttk.Entry(self.left_frame, textvariable=self.com_port_var, width=12).grid(row=15, column=1, sticky="w")

        #ttk.Label(self.left_frame, text="Baud rate").grid(row=14, column=0, sticky="w")
        self.baud_var = tk.IntVar(value=self.DEFAULTS["baud"])
        #ttk.Entry(self.left_frame, textvariable=self.baud_var, width=12).grid(row=14, column=1, sticky="w")

        #ttk.Label(self.left_frame, text="Cmd timeout (s)").grid(row=15, column=0, sticky="w")
        self.cmd_timeout_var = tk.DoubleVar(value=self.DEFAULTS["cmd_timeout"])
        #ttk.Entry(self.left_frame, textvariable=self.cmd_timeout_var, width=12).grid(row=15, column=1, sticky="w")

        ttk.Label(self.left_frame, text="Dwell delay (s)").grid(row=16, column=0, sticky="w")
        self.dwell_var = tk.DoubleVar(value=self.DEFAULTS["dwell"])
        ttk.Entry(self.left_frame, textvariable=self.dwell_var, width=12).grid(row=16, column=1, sticky="w")

        ttk.Label(self.left_frame, text="fieldStepsX (max 750)").grid(row=17, column=0, sticky="w")
        self.field_steps_x_var = tk.IntVar(value=self.DEFAULTS["field_steps_x"])
        ttk.Entry(self.left_frame, textvariable=self.field_steps_x_var, width=12).grid(row=17, column=1, sticky="w")

        ttk.Label(self.left_frame, text="fieldStepsY (max 750)").grid(row=18, column=0, sticky="w")
        self.field_steps_y_var = tk.IntVar(value=self.DEFAULTS["field_steps_y"])
        ttk.Entry(self.left_frame, textvariable=self.field_steps_y_var, width=12).grid(row=18, column=1, sticky="w")

        ttk.Label(self.left_frame, text="Spacing").grid(row=19, column=0, sticky="w")
        self.spacing_var = tk.IntVar(value=self.DEFAULTS["spacing"])
        ttk.Entry(self.left_frame, textvariable=self.spacing_var, width=12).grid(row=19, column=1, sticky="w")

        ttk.Label(self.left_frame, text="Step delay (us, min 250)").grid(row=20, column=0, sticky="w")
        self.step_delay_var = tk.IntVar(value=self.DEFAULTS["step_delay"])
        ttk.Entry(self.left_frame, textvariable=self.step_delay_var, width=12).grid(row=20, column=1, sticky="w")

        ttk.Label(self.left_frame, text="Movement path").grid(row=21, column=0, sticky="w")
        self.path_mode_var = tk.StringVar(
            value=_PATH_MODE_TO_LABEL.get(self.DEFAULTS["path_mode"], "Row by row")
        )
        ttk.Combobox(
            self.left_frame,
            textvariable=self.path_mode_var,
            values=tuple(_PATH_MODE_TO_LABEL.values()),
            state="readonly",
            width=22,
        ).grid(row=21, column=1, sticky="w")

        ttk.Label(self.left_frame, text="Enable pin state").grid(row=22, column=0, sticky="w")
        self.enable_pin_var = tk.IntVar(value=self.DEFAULTS["enable_pin"])
        ttk.Combobox(
            self.left_frame,
            textvariable=self.enable_pin_var,
            values=(0, 1),
            state="readonly",
            width=9,
        ).grid(row=22, column=1, sticky="w")
        ttk.Button(self.left_frame, text="Apply Enable", command=self.apply_enable_pin).grid(
            row=23, column=0, columnspan=2, pady=(4, 0), sticky="ew"
        )

        ttk.Separator(self.left_frame, orient="horizontal").grid(
            row=24, column=0, columnspan=2, pady=6, sticky="ew"
        )

        self.take_screenshot_var = tk.BooleanVar(value=self.DEFAULTS["take_screenshot"])
        ttk.Checkbutton(
            self.left_frame,
            text="Take screenshot after each move",
            variable=self.take_screenshot_var,
        ).grid(row=25, column=0, columnspan=2, sticky="w")
        self.autofocus_var = tk.BooleanVar(value=self.DEFAULTS["autofocus"])
        ttk.Checkbutton(
            self.left_frame,
            text="Press autofocus button before screenshot",
            variable=self.autofocus_var,
        ).grid(row=26, column=0, columnspan=2, sticky="w")
        self.autofocus_var.trace_add("write", self._on_autofocus_toggle)
        ttk.Label(self.left_frame, text="Autofocus wait (s)").grid(row=27, column=0, sticky="w")
        self.autofocus_delay_s_var = tk.DoubleVar(value=self.DEFAULTS["autofocus_delay_s"])
        self.autofocus_delay_s_entry = ttk.Entry(
            self.left_frame, textvariable=self.autofocus_delay_s_var, width=12
        )
        self.autofocus_delay_s_entry.grid(row=27, column=1, sticky="w")
        self.z_stack_enabled_var = tk.BooleanVar(value=self.DEFAULTS["z_stack_enabled"])
        ttk.Checkbutton(
            self.left_frame,
            text="Capture Z-stack at each position",
            variable=self.z_stack_enabled_var,
        ).grid(row=28, column=0, columnspan=2, sticky="w")
        ttk.Label(self.left_frame, text="Z-stack screenshots count").grid(row=29, column=0, sticky="w")
        self.z_stack_screenshots_var = tk.IntVar(value=self.DEFAULTS["z_stack_screenshots"])
        self.z_stack_screenshots_entry = ttk.Entry(
            self.left_frame, textvariable=self.z_stack_screenshots_var, width=12
        )
        self.z_stack_screenshots_entry.grid(row=29, column=1, sticky="w")
        ttk.Label(self.left_frame, text="Z-stack step (mcm, max 100)").grid(row=30, column=0, sticky="w")
        self.z_stack_step_mcm_var = tk.DoubleVar(value=self.DEFAULTS["z_stack_step_mcm"])
        self.z_stack_step_mcm_entry = ttk.Entry(
            self.left_frame, textvariable=self.z_stack_step_mcm_var, width=12
        )
        self.z_stack_step_mcm_entry.grid(row=30, column=1, sticky="w")
        self.z_stack_enabled_var.trace_add("write", self._on_z_stack_toggle)
        self._sync_z_stack_controls()

        ttk.Label(self.left_frame, text="Screenshot folder").grid(row=31, column=0, sticky="w")
        self.screenshot_dir_var = tk.StringVar(value=self.DEFAULTS["screenshot_dir"])
        ttk.Entry(self.left_frame, textvariable=self.screenshot_dir_var, width=12).grid(
            row=31, column=1, sticky="w"
        )
        ttk.Button(self.left_frame, text="Browse", command=self.pick_screenshot_dir).grid(
            row=32, column=0, columnspan=2, pady=(2, 0), sticky="ew"
        )

        ttk.Separator(self.left_frame, orient="horizontal").grid(
            row=33, column=0, columnspan=2, pady=6, sticky="ew"
        )

        ttk.Button(self.left_frame, text="Set parameters to default", command=self.reset_to_defaults).grid(
            row=34, column=0, columnspan=2, pady=(4, 0), sticky="ew"
        )
        
        ttk.Button(self.left_frame, text="Save JSON", command=self.save_json).grid(
            row=35, column=0, columnspan=2, sticky="ew"
        )
        ttk.Button(self.left_frame, text="Load JSON", command=self.load_json).grid(
            row=36, column=0, columnspan=2, sticky="ew"
        )
        ttk.Button(self.left_frame, text="Start Scan", command=self.start_scan).grid(
            row=37, column=0, columnspan=2, pady=(6, 0), sticky="ew"
        )
        ttk.Button(self.left_frame, text="Stop (Esc)", command=self.stop_scan).grid(
            row=38, column=0, columnspan=2, sticky="ew"
        )

        self.scan_status_var = tk.StringVar(value="Idle")
        ttk.Label(self.left_frame, textvariable=self.scan_status_var).grid(
            row=39, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )

        self.right_frame.rowconfigure(1, weight=1)
        self.right_frame.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(self.right_frame)
        self.v_scroll = ttk.Scrollbar(self.right_frame, orient="vertical", command=self.canvas.yview)
        self.h_scroll = ttk.Scrollbar(self.right_frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.v_scroll.set, xscrollcommand=self.h_scroll.set)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self.v_scroll.grid(row=1, column=1, sticky="ns")
        self.h_scroll.grid(row=2, column=0, sticky="ew")

        self.grid_container = tk.Frame(self.canvas)
        self.canvas.create_window((0, 0), window=self.grid_container, anchor="nw")
        self.grid_container.bind(
            "<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        ttk.Label(self.right_frame, text="Status log").grid(row=3, column=0, sticky="w", pady=(8, 2))
        self.log_text = tk.Text(self.right_frame, height=10, state="disabled", wrap="word")
        self.log_text.grid(row=4, column=0, sticky="nsew")
        self.log_scroll = ttk.Scrollbar(self.right_frame, orient="vertical", command=self.log_text.yview)
        self.log_scroll.grid(row=4, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=self.log_scroll.set)
        self.right_frame.rowconfigure(4, weight=1)

        self.cell_widgets = {}
        self.row_wl_entries = {}
        self.col_power_entries = {}
        self._virtual_matrix = None
        self.generate_grid()
        self.load_autosave_profile()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Escape>", self._on_escape_stop)

    def _on_escape_stop(self, _event=None):
        self.stop_scan()

    def set_status(self, text):
        self.scan_status_var.set(text)

    def append_log(self, text):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{time.strftime('%H:%M:%S')} | {text}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def ui_log(self, text):
        self.root.after(0, lambda: self.append_log(text))

    def ui_status(self, text):
        self.root.after(0, lambda: self.set_status(text))

    def clear_grid(self):
        for child in self.grid_container.winfo_children():
            child.destroy()
        self.cell_widgets.clear()
        self.row_wl_entries.clear()
        self.col_power_entries.clear()
        self._virtual_matrix = None

    @staticmethod
    def _matrix_from_linspaces(n, m, col_powers, row_wls):
        return [
            [{"power_percent": col_powers[c], "wavelength": row_wls[r]} for c in range(n)]
            for r in range(m)
        ]

    def generate_grid(self):
        try:
            n = int(self.n_var.get())
            m = int(self.m_var.get())
            power_min = float(self.power_min_var.get())
            power_max = float(self.power_max_var.get())
            wl_min = float(self.wl_min_var.get())
            wl_max = float(self.wl_max_var.get())
            _ = float(self.interval_var.get())
        except Exception as e:
            messagebox.showerror("Input error", f"Invalid numeric input: {e}")
            return

        if n <= 0 or m <= 0:
            messagebox.showerror("Input error", "N and M must be positive integers")
            return

        disable_individual = bool(self.disable_individual_var.get())
        self.clear_grid()

        col_powers = linspace(power_min, power_max, n)
        row_wls = linspace(wl_min, wl_max, m)

        if bool(self.skip_matrix_render_var.get()):
            self._virtual_matrix = self._matrix_from_linspaces(n, m, col_powers, row_wls)
            msg = (
                f"Matrix not drawn ({n}×{m} cells). Values follow power and wavelength ranges "
                "(same as a full grid with label-only cells). Load JSON to apply per-cell overrides, "
                "then use Generate Grid if you change N or M."
            )
            ttk.Label(self.grid_container, text=msg, wraplength=440, justify="left").grid(
                row=0, column=0, padx=10, pady=10, sticky="nw"
            )
            self.grid_container.update_idletasks()
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            if self.auto_scale_var.get():
                self.adjust_window_size_to_grid()
            return

        tk.Label(self.grid_container, text="", bg=self.grid_container.cget("bg")).grid(
            row=0, column=0, padx=4, pady=4
        )

        for c in range(n):
            frame = tk.Frame(self.grid_container, bg="#e9f0ff", bd=2, relief="ridge", padx=4, pady=4)
            frame.grid(row=0, column=c + 1, padx=2, pady=2, sticky="n")
            tk.Label(frame, text=f"Col {c} Power (%)", bg=frame.cget("bg")).pack()
            entry = ttk.Entry(frame, width=10)
            entry.insert(0, f"{col_powers[c]:g}")
            entry.pack()
            ttk.Button(frame, text="Apply", command=lambda col=c: self.apply_column_power(col)).pack(pady=(2, 0))
            self.col_power_entries[c] = entry

        tk.Frame(self.grid_container, bg=self.grid_container.cget("bg")).grid(row=0, column=n + 1)

        for r in range(m):
            row_frame = tk.Frame(self.grid_container, bg="#fff0e0", bd=2, relief="ridge", padx=4, pady=4)
            row_frame.grid(row=r + 1, column=n + 1, padx=2, pady=2, sticky="n")
            tk.Label(row_frame, text=f"Row {r} WL (nm)", bg=row_frame.cget("bg")).pack()
            row_entry = ttk.Entry(row_frame, width=10)
            row_entry.insert(0, f"{row_wls[r]:g}")
            row_entry.pack()
            ttk.Button(row_frame, text="Apply", command=lambda row=r: self.apply_row_wl(row)).pack(
                pady=(2, 0)
            )
            self.row_wl_entries[r] = row_entry

            for c in range(n):
                cell_frame = tk.Frame(
                    self.grid_container,
                    bg="white",
                    bd=1,
                    relief="solid",
                    highlightbackground="black",
                    highlightthickness=1,
                    padx=6,
                    pady=6,
                )
                cell_frame.grid(row=r + 1, column=c + 1, padx=0, pady=0, sticky="nsew")
                tk.Label(cell_frame, text=f"R{r}C{c}", bg="white").grid(row=0, column=0, columnspan=2)

                tk.Label(cell_frame, text="Power (%):", anchor="e", bg="white").grid(row=1, column=0, sticky="e")
                tk.Label(cell_frame, text="WL (nm):", anchor="e", bg="white").grid(row=2, column=0, sticky="e")

                if disable_individual:
                    power_w = tk.Label(cell_frame, text=f"{col_powers[c]:g}", bg="white")
                    wl_w = tk.Label(cell_frame, text=f"{row_wls[r]:g}", bg="white")
                    power_w.grid(row=1, column=1, sticky="w")
                    wl_w.grid(row=2, column=1, sticky="w")
                else:
                    power_w = ttk.Entry(cell_frame, width=8)
                    wl_w = ttk.Entry(cell_frame, width=8)
                    power_w.grid(row=1, column=1, sticky="w")
                    wl_w.grid(row=2, column=1, sticky="w")
                    power_w.insert(0, f"{col_powers[c]:g}")
                    wl_w.insert(0, f"{row_wls[r]:g}")
                self.cell_widgets[(r, c)] = {"power": power_w, "wl": wl_w}

        self.grid_container.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        if self.auto_scale_var.get():
            self.adjust_window_size_to_grid()

    # Doesn't adjust correctly
    def adjust_window_size_to_grid(self):
        self.root.update_idletasks()
        bbox = self.grid_container.bbox()
        if bbox is None:
            return
        try:
            x1, y1, x2, y2 = bbox
            width = x2 - x1 + 420
            height = y2 - y1 + 180
        except Exception:
            width = self.grid_container.winfo_reqwidth() + 420
            height = self.grid_container.winfo_reqheight() + 180

        width = min(width, int(self.root.winfo_screenwidth() * 0.9))
        height = min(height, int(self.root.winfo_screenheight() * 0.9))
        self.root.geometry(f"{width}x{height}")

    def apply_column_power(self, col):
        entry = self.col_power_entries.get(col)
        if entry is None:
            return
        try:
            value = float(entry.get())
        except Exception:
            messagebox.showerror("Error", f"Invalid power: {entry.get()}")
            return

        for (r, c), widgets in self.cell_widgets.items():
            if c != col:
                continue
            widget = widgets["power"]
            if isinstance(widget, (ttk.Entry, tk.Entry)):
                widget.delete(0, "end")
                widget.insert(0, f"{value:g}")
            else:
                widget.config(text=f"{value:g}")

    def apply_row_wl(self, row):
        entry = self.row_wl_entries.get(row)
        if entry is None:
            return
        try:
            value = float(entry.get())
        except Exception:
            messagebox.showerror("Error", f"Invalid wavelength: {entry.get()}")
            return

        for (r, c), widgets in self.cell_widgets.items():
            if r != row:
                continue
            widget = widgets["wl"]
            if isinstance(widget, (ttk.Entry, tk.Entry)):
                widget.delete(0, "end")
                widget.insert(0, f"{value:g}")
            else:
                widget.config(text=f"{value:g}")

    def get_matrix_values(self):
        if bool(self.skip_matrix_render_var.get()) and self._virtual_matrix is not None:
            return [[dict(cell) for cell in row] for row in self._virtual_matrix]
        if not self.cell_widgets:
            return []
        rows = sorted(set(r for (r, _) in self.cell_widgets.keys()))
        cols = sorted(set(c for (_, c) in self.cell_widgets.keys()))
        matrix = []
        for r in rows:
            row_vals = []
            for c in cols:
                widgets = self.cell_widgets[(r, c)]
                power_percent = self._widget_float(widgets["power"])
                wavelength = self._widget_float(widgets["wl"])
                row_vals.append({"power_percent": power_percent, "wavelength": wavelength})
            matrix.append(row_vals)
        return matrix

    @staticmethod
    def _widget_float(widget):
        try:
            if isinstance(widget, (ttk.Entry, tk.Entry)):
                return float(widget.get())
            return float(widget.cget("text"))
        except Exception:
            return None

    def _path_mode_key_from_ui(self):
        return _PATH_LABEL_TO_MODE.get(self.path_mode_var.get(), "row_major")

    def build_scan_config(self):
        return ScanConfig(
            n=int(self.n_var.get()),
            m=int(self.m_var.get()),
            field_steps_x=int(self.field_steps_x_var.get()),
            field_steps_y=int(self.field_steps_y_var.get()),
            spacing=int(self.spacing_var.get()),
            step_delay=int(self.step_delay_var.get()),
            baud=int(self.baud_var.get()),
            timeout_s=float(self.cmd_timeout_var.get()),
            dwell=float(self.dwell_var.get()),
            com_port=self.com_port_var.get().strip(),
            matrix_cells=self.get_matrix_values(),
            illumination_enabled=bool(self.illumination_enabled_var.get()),
            illumination_on_s=float(self.illumination_on_s_var.get()),
            illumination_off_s=float(self.interval_var.get()),
            illumination_callback=self.laser_controller.illuminate_once,
            screenshot_enabled=bool(self.take_screenshot_var.get()),
            screenshot_dir=self.screenshot_dir_var.get().strip(),
            autofocus_enabled=bool(self.autofocus_var.get()),
            autofocus_delay_s=float(self.autofocus_delay_s_var.get()),
            z_stack_enabled=bool(self.z_stack_enabled_var.get()),
            z_stack_screenshots=int(self.z_stack_screenshots_var.get()),
            z_stack_step_mcm=float(self.z_stack_step_mcm_var.get()),
            path_mode=self._path_mode_key_from_ui(),
        )

    def pick_screenshot_dir(self):
        folder = filedialog.askdirectory()
        if folder:
            self.screenshot_dir_var.set(folder)

    def _on_z_stack_toggle(self, *_):
        # Autofocus and Z-stack are mutually exclusive.
        if self.z_stack_enabled_var.get() and self.autofocus_var.get():
            self.autofocus_var.set(False)
        self._sync_z_stack_controls()

    def _on_autofocus_toggle(self, *_):
        # Autofocus and Z-stack are mutually exclusive.
        if self.autofocus_var.get() and self.z_stack_enabled_var.get():
            self.z_stack_enabled_var.set(False)
        else:
            self._sync_z_stack_controls()

    def _sync_z_stack_controls(self):
        if self.z_stack_enabled_var.get():
            self.z_stack_screenshots_entry.configure(state="normal")
            self.z_stack_step_mcm_entry.configure(state="normal")
            self.autofocus_delay_s_entry.configure(state="disabled")
        else:
            self.z_stack_screenshots_entry.configure(state="disabled")
            self.z_stack_step_mcm_entry.configure(state="disabled")
            self.autofocus_delay_s_entry.configure(state="normal")

    def validate_scan_settings(self):
        try:
            cfg = self.build_scan_config()
        except Exception as e:
            return False, f"Invalid numeric motor/matrix input: {e}"
        return validate_scan_settings(cfg)

    def start_scan(self):
        if self.scan_running:
            messagebox.showinfo("Busy", "Scan is already running")
            return
        ok, error = self.validate_scan_settings()
        if not ok:
            messagebox.showerror("Validation error", error)
            return

        self.stop_event.clear()
        self.scan_running = True
        self.set_status("Running scan")
        self.append_log(f"Starting scan — {self.path_mode_var.get()}")
        self.scan_thread = threading.Thread(target=self.scan_worker, daemon=True)
        self.scan_thread.start()

    def stop_scan(self):
        if not self.scan_running:
            self.append_log("Stop requested, but no scan is running")
            return
        self.stop_event.set()
        self.append_log("Stop requested")

    def scan_worker(self):
        try:
            cfg = self.build_scan_config()
            self.motor.run_scan(cfg)
        except Exception as e:
            self.ui_log(f"Scan failed: {e}")
            self.ui_status(f"Scan failed: {e}")
        finally:
            self.scan_running = False
            self.root.after(0, self.autosave_profile)

    def _open_motor_with_config(self, cfg):
        self.motor.open(cfg.com_port, cfg.baud)
        field_response = self.motor.sync_field_steps(cfg.field_steps_x, cfg.field_steps_y, cfg.timeout_s)
        if field_response:
            self.append_log(field_response)
        step_response = self.motor.sync_step_delay(cfg.step_delay, cfg.timeout_s)
        if step_response:
            self.append_log(step_response)

    def apply_enable_pin(self):
        if self.scan_running:
            messagebox.showwarning("Busy", "Cannot set enable pin while scan is running")
            return
        ok, error = self.validate_scan_settings()
        if not ok:
            messagebox.showerror("Validation error", error)
            return
        try:
            value = int(self.enable_pin_var.get())
            if value not in (0, 1):
                raise ValueError("Enable pin state must be 0 or 1")
            cfg = self.build_scan_config()
            self._open_motor_with_config(cfg)
            response = self.motor.send_command_collect(f"EP {value}", cfg.timeout_s)
            if response:
                self.set_status(f"Enable pin set: {response[-1]}")
            else:
                self.set_status(f"Enable pin set to {value}")
        except Exception as e:
            messagebox.showerror("Enable pin error", str(e))
            self.append_log(f"Enable pin error: {e}")
        finally:
            self.motor.close()

    # Doesn't work because of .open
    def go_home(self):
        if self.scan_running:
            messagebox.showwarning("Busy", "Cannot Go Home while scan is running")
            return
        ok, error = self.validate_scan_settings()
        if not ok:
            messagebox.showerror("Validation error", error)
            return
        try:
            cfg = self.build_scan_config()
            self._open_motor_with_config(cfg)
            self.motor.send_command_wait_done("GO 0 0", cfg.timeout_s)
            self.set_status("Go Home complete (GO 0 0)")
        except Exception as e:
            messagebox.showerror("Go Home error", str(e))
            self.append_log(f"Go Home error: {e}")
        finally:
            self.motor.close()
    # Doesn't work because of .open
    def set_home(self):
        if self.scan_running:
            messagebox.showwarning("Busy", "Cannot Set Home while scan is running")
            return
        ok, error = self.validate_scan_settings()
        if not ok:
            messagebox.showerror("Validation error", error)
            return
        try:
            cfg = self.build_scan_config()
            self._open_motor_with_config(cfg)
            self.motor.send_command_collect("HOME", cfg.timeout_s)
            self.set_status("Set Home command sent")
        except Exception as e:
            messagebox.showerror("Set Home error", str(e))
            self.append_log(f"Set Home error: {e}")
        finally:
            self.motor.close()
    # Doesn't work because of .open
    def send_position(self):
        if self.scan_running:
            messagebox.showwarning("Busy", "Cannot query Position while scan is running")
            return
        ok, error = self.validate_scan_settings()
        if not ok:
            messagebox.showerror("Validation error", error)
            return
        try:
            cfg = self.build_scan_config()
            self._open_motor_with_config(cfg)
            lines = self.motor.send_command_collect("POS", cfg.timeout_s)
            if lines:
                self.set_status(f"Position response: {lines[-1]}")
        except Exception as e:
            messagebox.showerror("Position error", str(e))
            self.append_log(f"Position error: {e}")
        finally:
            self.motor.close()

    def save_json(self):
        file_path = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("JSON files", "*.json"), ("All", "*.*")]
        )
        if not file_path:
            return
        try:
            self._write_profile_to_path(Path(file_path))
            messagebox.showinfo("Saved", f"Saved to {file_path}")
        except Exception as e:
            messagebox.showerror("Save error", str(e))

    def load_json(self):
        file_path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json"), ("All", "*.*")])
        if not file_path:
            return
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._apply_profile_data(data)
            messagebox.showinfo("Loaded", f"Loaded {file_path}")
        except Exception as e:
            messagebox.showerror("Load error", str(e))

    def _collect_profile_data(self):
        matrix = self.get_matrix_values()
        if not matrix:
            matrix = []
        return {
            "N": int(self.n_var.get()),
            "M": int(self.m_var.get()),
            "power_range": [float(self.power_min_var.get()), float(self.power_max_var.get())],
            "wavelength_range": [float(self.wl_min_var.get()), float(self.wl_max_var.get())],
            "interval_seconds": float(self.interval_var.get()),
            "illumination_enabled": bool(self.illumination_enabled_var.get()),
            "illumination_on_seconds": float(self.illumination_on_s_var.get()),
            "disable_individual": bool(self.disable_individual_var.get()),
            "skip_matrix_render": bool(self.skip_matrix_render_var.get()),
            "movement": {
                "com_port": self.com_port_var.get(),
                "baud": int(self.baud_var.get()),
                "command_timeout_seconds": float(self.cmd_timeout_var.get()),
                "dwell_seconds": float(self.dwell_var.get()),
                "fieldStepsX": int(self.field_steps_x_var.get()),
                "fieldStepsY": int(self.field_steps_y_var.get()),
                "spacing": int(self.spacing_var.get()),
                "path_mode": self._path_mode_key_from_ui(),
                "stepDelay": int(self.step_delay_var.get()),
                "screenshot_enabled": bool(self.take_screenshot_var.get()),
                "screenshot_dir": self.screenshot_dir_var.get().strip(),
                "autofocus_enabled": bool(self.autofocus_var.get()),
                "autofocus_delay_seconds": float(self.autofocus_delay_s_var.get()),
                "z_stack_enabled": bool(self.z_stack_enabled_var.get()),
                "z_stack_screenshots": int(self.z_stack_screenshots_var.get()),
                "z_stack_step_mcm": float(self.z_stack_step_mcm_var.get()),
            },
            "cells": matrix,
        }

    def _write_profile_to_path(self, path: Path):
        data = self._collect_profile_data()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _apply_profile_data(self, data):
        try:
            n = int(data.get("N", data.get("n", self.n_var.get())))
            m = int(data.get("M", data.get("m", self.m_var.get())))
            power_rng = data.get("power_range", [self.power_min_var.get(), self.power_max_var.get()])
            wl_rng = data.get("wavelength_range", [self.wl_min_var.get(), self.wl_max_var.get()])
            disable_ind = bool(data.get("disable_individual", self.disable_individual_var.get()))
            interval = float(data.get("interval_seconds", self.interval_var.get()))
            movement = data.get("movement", {})
        except Exception as e:
            messagebox.showerror("Data error", f"Invalid JSON structure: {e}")
            return

        self.n_var.set(n)
        self.m_var.set(m)
        self.disable_individual_var.set(disable_ind)
        self.skip_matrix_render_var.set(bool(data.get("skip_matrix_render", False)))
        self.interval_var.set(interval)
        self.illumination_enabled_var.set(bool(data.get("illumination_enabled", self.illumination_enabled_var.get())))
        self.illumination_on_s_var.set(
            float(data.get("illumination_on_seconds", self.illumination_on_s_var.get()))
        )
        try:
            self.power_min_var.set(float(power_rng[0]))
            self.power_max_var.set(float(power_rng[1]))
            self.wl_min_var.set(float(wl_rng[0]))
            self.wl_max_var.set(float(wl_rng[1]))
        except Exception:
            pass

        self.com_port_var.set(str(movement.get("com_port", self.com_port_var.get())))
        self.baud_var.set(int(movement.get("baud", self.baud_var.get())))
        self.cmd_timeout_var.set(float(movement.get("command_timeout_seconds", self.cmd_timeout_var.get())))
        self.dwell_var.set(float(movement.get("dwell_seconds", self.dwell_var.get())))
        self.field_steps_x_var.set(int(movement.get("fieldStepsX", self.field_steps_x_var.get())))
        self.field_steps_y_var.set(int(movement.get("fieldStepsY", self.field_steps_y_var.get())))
        self.spacing_var.set(int(movement.get("spacing", self.spacing_var.get())))
        pm = str(movement.get("path_mode", "row_major"))
        self.path_mode_var.set(_PATH_MODE_TO_LABEL.get(pm, _PATH_MODE_TO_LABEL["row_major"]))
        self.step_delay_var.set(int(movement.get("stepDelay", self.step_delay_var.get())))
        self.take_screenshot_var.set(bool(movement.get("screenshot_enabled", self.take_screenshot_var.get())))
        self.screenshot_dir_var.set(str(movement.get("screenshot_dir", self.screenshot_dir_var.get())))
        self.autofocus_var.set(bool(movement.get("autofocus_enabled", self.autofocus_var.get())))
        delay_key = movement.get(
            "autofocus_delay_seconds", movement.get("autofocus_delay_s", self.autofocus_delay_s_var.get())
        )
        try:
            self.autofocus_delay_s_var.set(float(delay_key))
        except (TypeError, ValueError):
            pass
        self.z_stack_enabled_var.set(bool(movement.get("z_stack_enabled", self.z_stack_enabled_var.get())))
        z_count = movement.get("z_stack_screenshots", movement.get("z_stack_steps", self.z_stack_screenshots_var.get()))
        self.z_stack_screenshots_var.set(int(z_count))
        self.z_stack_step_mcm_var.set(float(movement.get("z_stack_step_mcm", self.z_stack_step_mcm_var.get())))
        self._sync_z_stack_controls()

        self.generate_grid()

        cells = data.get("cells")
        if cells:
            vm = self._virtual_matrix
            if vm is not None and bool(self.skip_matrix_render_var.get()):
                for r, row in enumerate(cells):
                    if r >= len(vm):
                        break
                    for c, cell in enumerate(row):
                        if c >= len(vm[r]):
                            break
                        if "power_percent" in cell and cell["power_percent"] is not None:
                            vm[r][c]["power_percent"] = float(cell["power_percent"])
                        if "wavelength" in cell and cell["wavelength"] is not None:
                            vm[r][c]["wavelength"] = float(cell["wavelength"])
            else:
                for r, row in enumerate(cells):
                    for c, cell in enumerate(row):
                        if (r, c) not in self.cell_widgets:
                            continue
                        widgets = self.cell_widgets[(r, c)]
                        if "power_percent" in cell and cell["power_percent"] is not None:
                            widget = widgets["power"]
                            if isinstance(widget, (ttk.Entry, tk.Entry)):
                                widget.delete(0, "end")
                                widget.insert(0, f"{cell['power_percent']:g}")
                            else:
                                widget.config(text=f"{cell['power_percent']:g}")
                        if "wavelength" in cell and cell["wavelength"] is not None:
                            widget = widgets["wl"]
                            if isinstance(widget, (ttk.Entry, tk.Entry)):
                                widget.delete(0, "end")
                                widget.insert(0, f"{cell['wavelength']:g}")
                            else:
                                widget.config(text=f"{cell['wavelength']:g}")

    def autosave_profile(self):
        try:
            self._write_profile_to_path(self.autosave_path)
            self.append_log(f"Autosaved profile to {self.autosave_path.name}")
        except Exception as e:
            self.append_log(f"Autosave failed: {e}")

    def load_autosave_profile(self):
        if not self.autosave_path.exists():
            return
        try:
            with open(self.autosave_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._apply_profile_data(data)
            self.append_log(f"Loaded autosave profile from {self.autosave_path.name}")
        except Exception as e:
            self.append_log(f"Autosave load failed: {e}")

    def reset_to_defaults(self):
        self.n_var.set(self.DEFAULTS["n"])
        self.m_var.set(self.DEFAULTS["m"])
        self.power_min_var.set(self.DEFAULTS["power_min"])
        self.power_max_var.set(self.DEFAULTS["power_max"])
        self.wl_min_var.set(self.DEFAULTS["wl_min"])
        self.wl_max_var.set(self.DEFAULTS["wl_max"])
        self.interval_var.set(self.DEFAULTS["interval"])
        self.illumination_enabled_var.set(self.DEFAULTS["illumination_enabled"])
        self.illumination_on_s_var.set(self.DEFAULTS["illumination_on_s"])
        self.disable_individual_var.set(self.DEFAULTS["disable_individual"])
        self.skip_matrix_render_var.set(self.DEFAULTS["skip_matrix_render"])
        self.com_port_var.set(self.DEFAULTS["com_port"])
        self.baud_var.set(self.DEFAULTS["baud"])
        self.cmd_timeout_var.set(self.DEFAULTS["cmd_timeout"])
        self.dwell_var.set(self.DEFAULTS["dwell"])
        self.field_steps_x_var.set(self.DEFAULTS["field_steps_x"])
        self.field_steps_y_var.set(self.DEFAULTS["field_steps_y"])
        self.spacing_var.set(self.DEFAULTS["spacing"])
        self.path_mode_var.set(_PATH_MODE_TO_LABEL[self.DEFAULTS["path_mode"]])
        self.step_delay_var.set(self.DEFAULTS["step_delay"])
        self.take_screenshot_var.set(self.DEFAULTS["take_screenshot"])
        self.autofocus_var.set(self.DEFAULTS["autofocus"])
        self.autofocus_delay_s_var.set(self.DEFAULTS["autofocus_delay_s"])
        self.z_stack_enabled_var.set(self.DEFAULTS["z_stack_enabled"])
        self.z_stack_screenshots_var.set(self.DEFAULTS["z_stack_screenshots"])
        self.z_stack_step_mcm_var.set(self.DEFAULTS["z_stack_step_mcm"])
        self.screenshot_dir_var.set(self.DEFAULTS["screenshot_dir"])
        self.enable_pin_var.set(self.DEFAULTS["enable_pin"])
        self.generate_grid()
        self.set_status("Parameters reset to default")
        self.append_log("Parameters reset to default")

    def on_close(self):
        self.laser_controller.shutdown()
        self.autosave_profile()
        self.root.destroy()
