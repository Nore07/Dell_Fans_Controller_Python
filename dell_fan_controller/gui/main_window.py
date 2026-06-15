"""主窗口 GUI。"""

from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk
from typing import Callable

import customtkinter as ctk

from dell_fan_controller.config_manager import (
    AppConfig,
    ConfigManager,
    SourceThermostatConfig,
    ThermostatConfig,
)
from dell_fan_controller.autostart import is_enabled as autostart_is_enabled
from dell_fan_controller.autostart import is_supported as autostart_is_supported
from dell_fan_controller.autostart import set_enabled as set_autostart_enabled
from dell_fan_controller.fan_control import FanController
from dell_fan_controller.gui.history_panel import HistoryPanel
from dell_fan_controller.gui.theme import APP_SUBTITLE, APP_TITLE, COLORS, FONTS
from dell_fan_controller.gui.tray_icon import TrayIcon
from dell_fan_controller.history_store import HistoryStore
from dell_fan_controller.ipmi_client import IpmiClient
from dell_fan_controller.multi_thermostat import calculate_multi_source_fan_speed
from dell_fan_controller.sensor_parser import (
    AmbientTemperature,
    CpuTemperature,
    FanReading,
    average_fan_rpm,
    classify_sensor_status,
    parse_sensors,
    pick_ambient_temperatures,
    pick_cpu_temperatures,
    pick_fan_readings,
)
from dell_fan_controller.single_instance import SingleInstance


class MainWindow(ctk.CTk):
    def __init__(self, *, start_minimized: bool = False) -> None:
        super().__init__()
        self._start_minimized = start_minimized

        self.config_manager = ConfigManager()
        self.app_config = self.config_manager.load()
        self.history_store = HistoryStore()
        self._last_event_messages: set[str] = set()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.configure(fg_color=COLORS["bg"])

        self.title(f"{APP_TITLE}")
        self._apply_initial_geometry()

        self.use_cpu_var = tk.BooleanVar(value=True)
        self.use_inlet_var = tk.BooleanVar(value=False)
        self.use_exhaust_var = tk.BooleanVar(value=False)
        self.active_mode = "auto"

        self._monitoring = False
        self._monitor_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._ui_lock = threading.Lock()
        self._quitting = False
        self._tray = TrayIcon(
            title=APP_TITLE,
            on_show=lambda: self.after(0, self._show_from_tray),
            on_quit=lambda: self.after(0, self._confirm_quit),
        )

        self._build_layout()
        self._load_config_to_ui()
        self._refresh_ipmi_status()
        self._tray.start()
        self._update_tray_title()
        self.after(300, self._apply_startup_options)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_initial_geometry(self) -> None:
        self.update_idletasks()
        screen_w = max(self.winfo_screenwidth(), 1024)
        screen_h = max(self.winfo_screenheight(), 768)
        width = min(1120, int(screen_w * 0.92))
        height = min(920, int(screen_h * 0.88))
        self.geometry(f"{width}x{height}")
        self.minsize(760, 560)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)

        self._content = ctk.CTkScrollableFrame(
            self,
            fg_color=COLORS["bg"],
            scrollbar_button_color=COLORS["border"],
            scrollbar_button_hover_color=COLORS["accent_hover"],
        )
        self._content.grid(row=0, column=0, sticky="nsew")
        self._content.grid_columnconfigure(0, weight=1)
        self._content.grid_rowconfigure(4, weight=1, minsize=320)

        self._build_header()
        self._build_top_row()
        self._build_fan_panel()
        self._build_control_panels()
        self._build_bottom_tabs()
        self._build_status_bar()

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self._content, fg_color=COLORS["surface"], corner_radius=16)
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
        header.grid_columnconfigure(1, weight=1)

        title_wrap = ctk.CTkFrame(header, fg_color="transparent")
        title_wrap.grid(row=0, column=0, sticky="w", padx=20, pady=16)
        ctk.CTkLabel(
            title_wrap,
            text=APP_TITLE,
            font=FONTS["title"],
            text_color=COLORS["text"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_wrap,
            text=APP_SUBTITLE,
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).pack(anchor="w", pady=(4, 0))

        status_wrap = ctk.CTkFrame(header, fg_color="transparent")
        status_wrap.grid(row=0, column=1, sticky="e", padx=20, pady=16)

        self.status_badge = ctk.CTkLabel(
            status_wrap,
            text="● 未监听",
            font=FONTS["body"],
            text_color=COLORS["muted"],
            fg_color=COLORS["surface_alt"],
            corner_radius=20,
            width=120,
            height=36,
        )
        self.status_badge.pack(side="right", padx=(8, 0))

        self.monitor_btn = ctk.CTkButton(
            status_wrap,
            text="开始监听",
            width=120,
            height=36,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            command=self._toggle_monitoring,
        )
        self.monitor_btn.pack(side="right")

        ctk.CTkButton(
            status_wrap,
            text="退出",
            width=72,
            height=36,
            fg_color=COLORS["surface_alt"],
            hover_color="#8b3030",
            command=self._confirm_quit,
        ).pack(side="right", padx=(8, 0))

    def _card(self, parent: ctk.CTkFrame, title: str) -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, fg_color=COLORS["surface"], corner_radius=16)
        ctk.CTkLabel(
            card,
            text=title,
            font=FONTS["heading"],
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=18, pady=(16, 8))
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        return body

    def _build_top_row(self) -> None:
        row = ctk.CTkFrame(self._content, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 12))
        row.grid_columnconfigure(0, weight=2)
        row.grid_columnconfigure(1, weight=3)

        temp_card = ctk.CTkFrame(row, fg_color=COLORS["surface"], corner_radius=16)
        temp_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        ctk.CTkLabel(
            temp_card,
            text="温度监控",
            font=FONTS["heading"],
            text_color=COLORS["muted"],
        ).pack(anchor="w", padx=20, pady=(18, 0))

        self.cpu_temps_frame = ctk.CTkFrame(temp_card, fg_color="transparent")
        self.cpu_temps_frame.pack(fill="x", padx=16, pady=(10, 0))

        self.ambient_temps_frame = ctk.CTkFrame(temp_card, fg_color="transparent")
        self.ambient_temps_frame.pack(fill="x", padx=16, pady=(6, 0))

        self.temp_summary_label = ctk.CTkLabel(
            temp_card,
            text="等待读取传感器…",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            wraplength=320,
            justify="left",
        )
        self.temp_summary_label.pack(anchor="w", padx=20, pady=(8, 0))

        self.decision_label = ctk.CTkLabel(
            temp_card,
            text="",
            font=FONTS["small"],
            text_color=COLORS["info"],
            wraplength=320,
            justify="left",
        )
        self.decision_label.pack(anchor="w", padx=20, pady=(8, 18))

        conn_card = ctk.CTkFrame(row, fg_color=COLORS["surface"], corner_radius=16)
        conn_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        conn_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            conn_card,
            text="iDRAC 连接",
            font=FONTS["heading"],
            text_color=COLORS["text"],
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=20, pady=(16, 10))

        self._labeled_entry(conn_card, "IP 地址", 1, "ip_entry")
        self._labeled_entry(conn_card, "用户名", 2, "user_entry")
        self._labeled_entry(conn_card, "密码", 3, "password_entry", show="*")

        btn_row = ctk.CTkFrame(conn_card, fg_color="transparent")
        btn_row.grid(row=4, column=0, columnspan=3, sticky="ew", padx=20, pady=(8, 16))
        ctk.CTkButton(
            btn_row,
            text="打开 iDRAC 控制台",
            fg_color=COLORS["surface_alt"],
            hover_color=COLORS["border"],
            command=self._open_idrac,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btn_row,
            text="保存连接",
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            command=self._save_connection,
        ).pack(side="left")
        ctk.CTkButton(
            btn_row,
            text="立即刷新",
            fg_color=COLORS["surface_alt"],
            hover_color=COLORS["border"],
            command=self._refresh_once,
        ).pack(side="left", padx=(8, 0))

        self.ipmi_status_label = ctk.CTkLabel(
            conn_card,
            text="",
            font=FONTS["small"],
            text_color=COLORS["warning"],
            wraplength=520,
            justify="left",
        )
        self.ipmi_status_label.grid(
            row=5, column=0, columnspan=3, sticky="w", padx=20, pady=(0, 8)
        )

        options_row = ctk.CTkFrame(conn_card, fg_color="transparent")
        options_row.grid(row=6, column=0, columnspan=3, sticky="w", padx=20, pady=(0, 14))
        self.autostart_var = tk.BooleanVar(value=False)
        self.auto_monitor_var = tk.BooleanVar(value=False)
        self.silent_start_var = tk.BooleanVar(value=False)
        self.autostart_checkbox = ctk.CTkCheckBox(
            options_row,
            text="开机自启动",
            variable=self.autostart_var,
            font=FONTS["small"],
            command=self._on_autostart_toggle,
        )
        self.autostart_checkbox.pack(anchor="w")
        self.silent_start_checkbox = ctk.CTkCheckBox(
            options_row,
            text="静默启动（启动后直接进入托盘后台）",
            variable=self.silent_start_var,
            font=FONTS["small"],
            command=self._on_silent_start_toggle,
        )
        self.silent_start_checkbox.pack(anchor="w", pady=(6, 0))
        self.auto_monitor_checkbox = ctk.CTkCheckBox(
            options_row,
            text="启动后自动开始监听",
            variable=self.auto_monitor_var,
            font=FONTS["small"],
            command=self._on_auto_monitor_toggle,
        )
        self.auto_monitor_checkbox.pack(anchor="w", pady=(6, 0))
        if not autostart_is_supported():
            self.autostart_checkbox.configure(state="disabled")

    def _labeled_entry(
        self,
        parent: ctk.CTkFrame,
        label: str,
        row: int,
        attr: str,
        show: str | None = None,
    ) -> None:
        ctk.CTkLabel(
            parent,
            text=label,
            font=FONTS["body"],
            text_color=COLORS["muted"],
        ).grid(row=row, column=0, sticky="w", padx=(20, 8), pady=6)
        entry = ctk.CTkEntry(
            parent,
            height=36,
            fg_color=COLORS["surface_alt"],
            border_color=COLORS["border"],
            show=show,
        )
        entry.grid(row=row, column=1, columnspan=2, sticky="ew", padx=(0, 20), pady=6)
        setattr(self, attr, entry)

    def _build_control_panels(self) -> None:
        panel = ctk.CTkFrame(self._content, fg_color="transparent")
        panel.grid(row=3, column=0, sticky="nsew", padx=20, pady=(0, 12))
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)

        mode_bar = ctk.CTkFrame(panel, fg_color=COLORS["surface"], corner_radius=16)
        mode_bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        ctk.CTkLabel(
            mode_bar,
            text="控制模式",
            font=FONTS["heading"],
            text_color=COLORS["text"],
        ).pack(side="left", padx=20, pady=14)

        self.ui_mode_var = tk.StringVar(value="thermostat")
        ctk.CTkRadioButton(
            mode_bar,
            text="恒温调速",
            variable=self.ui_mode_var,
            value="thermostat",
            command=self._on_ui_mode_change,
            font=FONTS["body"],
        ).pack(side="left", padx=8)
        ctk.CTkRadioButton(
            mode_bar,
            text="手动调速",
            variable=self.ui_mode_var,
            value="manual",
            command=self._on_ui_mode_change,
            font=FONTS["body"],
        ).pack(side="left", padx=8)

        self.active_mode_label = ctk.CTkLabel(
            mode_bar,
            text="",
            font=FONTS["small"],
            text_color=COLORS["info"],
        )
        self.active_mode_label.pack(side="left", padx=(16, 0))

        ctk.CTkButton(
            mode_bar,
            text="恢复自动",
            width=100,
            height=32,
            fg_color=COLORS["surface_alt"],
            hover_color=COLORS["border"],
            command=self._reset_to_auto_mode,
        ).pack(side="right", padx=20, pady=10)

        manual_body = self._card(panel, "手动设置")
        self.manual_card = manual_body.master
        self.manual_card.grid(row=1, column=0, sticky="new")
        manual_body.grid_columnconfigure(0, weight=1)
        self._build_manual_panel(manual_body)

        thermo_body = self._card(panel, "恒温规则")
        self.thermo_card = thermo_body.master
        self.thermo_card.grid(row=1, column=0, sticky="nsew")
        thermo_body.grid_columnconfigure(0, weight=1)
        thermo_body.grid_columnconfigure(1, weight=1)
        thermo_body.grid_rowconfigure(0, weight=1)

        left_col = ctk.CTkFrame(thermo_body, fg_color="transparent")
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.promax_entry, _ = self._rule_row(
            left_col,
            "温度 ≥",
            "°C 时恢复 iDRAC 自动",
            suffix=None,
        )
        self.max_entry, self.maxz_entry = self._rule_row(
            left_col,
            "温度 ≥",
            "°C 时转速",
            suffix="%",
        )
        self.min_entry, self.minz_entry = self._rule_row(
            left_col,
            "温度 ≤",
            "°C 时转速",
            suffix="%",
        )

        interval_row = ctk.CTkFrame(left_col, fg_color="transparent")
        interval_row.pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(
            interval_row,
            text="监听间隔",
            font=FONTS["body"],
            text_color=COLORS["muted"],
        ).pack(side="left")
        self.interval_entry = ctk.CTkEntry(
            interval_row,
            width=70,
            fg_color=COLORS["surface_alt"],
            border_color=COLORS["border"],
        )
        self.interval_entry.pack(side="left", padx=8)
        ctk.CTkLabel(
            interval_row,
            text="秒",
            font=FONTS["body"],
            text_color=COLORS["muted"],
        ).pack(side="left")

        btn_col = ctk.CTkFrame(left_col, fg_color="transparent")
        btn_col.pack(fill="x", pady=(12, 0))
        btn_col.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(
            btn_col,
            text="保存温控参数",
            fg_color=COLORS["surface_alt"],
            hover_color=COLORS["border"],
            command=self._save_thermostat_params,
        ).grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ctk.CTkButton(
            btn_col,
            text="确认应用恒温模式",
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            command=self._apply_thermostat_mode,
        ).grid(row=1, column=0, sticky="ew")

        source_box = ctk.CTkFrame(thermo_body, fg_color=COLORS["surface_alt"], corner_radius=10)
        source_box.grid(row=0, column=1, sticky="nsew")
        ctk.CTkLabel(
            source_box,
            text="多维度温控来源",
            font=FONTS["small"],
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=12, pady=(10, 4))
        checks = ctk.CTkFrame(source_box, fg_color="transparent")
        checks.pack(anchor="w", padx=12, pady=(0, 6))
        ctk.CTkCheckBox(checks, text="CPU", variable=self.use_cpu_var, font=FONTS["small"]).pack(
            side="left", padx=(0, 10)
        )
        ctk.CTkCheckBox(checks, text="进风", variable=self.use_inlet_var, font=FONTS["small"]).pack(
            side="left", padx=(0, 10)
        )
        ctk.CTkCheckBox(
            checks, text="排风", variable=self.use_exhaust_var, font=FONTS["small"]
        ).pack(side="left")

        self.inlet_max_entry, self.inlet_maxz_entry = self._rule_row(
            source_box, "进风 ≥", "°C →", suffix="%"
        )
        self.inlet_min_entry, self.inlet_minz_entry = self._rule_row(
            source_box, "进风 ≤", "°C →", suffix="%"
        )
        self.exhaust_max_entry, self.exhaust_maxz_entry = self._rule_row(
            source_box, "排风 ≥", "°C →", suffix="%"
        )
        self.exhaust_min_entry, self.exhaust_minz_entry = self._rule_row(
            source_box, "排风 ≤", "°C →", suffix="%"
        )
        ctk.CTkLabel(source_box, text="").pack(pady=4)
        self._update_control_panel_visibility()

    def _active_mode_text(self) -> str:
        labels = {
            "auto": "iDRAC 自动",
            "thermostat": "恒温调速",
            "manual": "手动调速",
        }
        return f"当前生效：{labels.get(self.active_mode, self.active_mode)}"

    def _update_active_mode_label(self) -> None:
        colors = {
            "auto": COLORS["success"],
            "thermostat": COLORS["accent"],
            "manual": COLORS["warning"],
        }
        self.active_mode_label.configure(
            text=self._active_mode_text(),
            text_color=colors.get(self.active_mode, COLORS["info"]),
        )

    def _update_control_panel_visibility(self) -> None:
        if self.ui_mode_var.get() == "manual":
            self.manual_card.grid(sticky="new")
            self.thermo_card.grid_remove()
        else:
            self.thermo_card.grid(sticky="nsew")
            self.manual_card.grid_remove()

    def _on_ui_mode_change(self) -> None:
        self._update_control_panel_visibility()
        preview = "恒温规则" if self.ui_mode_var.get() == "thermostat" else "手动设置"
        self._set_footer(f"正在编辑{preview}（需点击确认按钮后才会生效）")

    def _build_manual_panel(self, parent: ctk.CTkFrame) -> None:
        hero = ctk.CTkFrame(parent, fg_color=COLORS["surface_alt"], corner_radius=14)
        hero.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        hero.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            hero,
            text="目标转速",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).grid(row=0, column=0, pady=(16, 0))

        self.manual_value_label = ctk.CTkLabel(
            hero,
            text="30%",
            font=("Segoe UI", 44, "bold"),
            text_color=COLORS["accent"],
        )
        self.manual_value_label.grid(row=1, column=0, pady=(4, 16))

        slider_box = ctk.CTkFrame(parent, fg_color="transparent")
        slider_box.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        slider_box.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            slider_box,
            text="0%",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).grid(row=0, column=0, padx=(0, 8))
        self.manual_slider = ctk.CTkSlider(
            slider_box,
            from_=0,
            to=100,
            number_of_steps=100,
            button_color=COLORS["accent"],
            progress_color=COLORS["accent"],
            command=self._on_manual_slider,
        )
        self.manual_slider.set(30)
        self.manual_slider.grid(row=0, column=1, sticky="ew")
        ctk.CTkLabel(
            slider_box,
            text="100%",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).grid(row=0, column=2, padx=(8, 0))

        preset_box = ctk.CTkFrame(parent, fg_color="transparent")
        preset_box.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        ctk.CTkLabel(
            preset_box,
            text="快捷档位",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).pack(anchor="w", pady=(0, 8))

        preset_row = ctk.CTkFrame(preset_box, fg_color="transparent")
        preset_row.pack(fill="x")
        for index, (label, value) in enumerate(
            (("静音", 15), ("平衡", 30), ("性能", 50), ("全速", 100))
        ):
            ctk.CTkButton(
                preset_row,
                text=label,
                width=72,
                height=32,
                fg_color=COLORS["surface_alt"],
                hover_color=COLORS["border"],
                command=lambda v=value: self._set_manual_preset(v),
            ).grid(row=0, column=index, padx=(0 if index == 0 else 6, 0), sticky="ew")
            preset_row.grid_columnconfigure(index, weight=1)

        action_box = ctk.CTkFrame(parent, fg_color="transparent")
        action_box.grid(row=3, column=0, sticky="ew", pady=(4, 0))
        action_box.grid_columnconfigure(0, weight=1)

        ctk.CTkButton(
            action_box,
            text="确认应用手动模式",
            height=40,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            command=self._apply_manual_mode,
        ).grid(row=0, column=0, sticky="ew")

        ctk.CTkLabel(
            parent,
            text="选择转速后点击确认，才会切换为手动模式并下发到 iDRAC。",
            font=FONTS["small"],
            text_color=COLORS["muted"],
            wraplength=360,
            justify="left",
        ).grid(row=4, column=0, sticky="w", pady=(12, 0))

    def _set_manual_preset(self, value: int) -> None:
        self.manual_slider.set(value)
        self._on_manual_slider(value)

    def _build_fan_panel(self) -> None:
        panel = ctk.CTkFrame(self._content, fg_color=COLORS["surface"], corner_radius=16)
        panel.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 12))
        ctk.CTkLabel(
            panel,
            text="风扇 RPM 监控",
            font=FONTS["heading"],
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=18, pady=(14, 6))
        self.fan_frame = ctk.CTkFrame(panel, fg_color="transparent")
        self.fan_frame.pack(fill="x", padx=16, pady=(0, 14))
        self.fan_alert_label = ctk.CTkLabel(
            panel,
            text="",
            font=FONTS["small"],
            text_color=COLORS["warning"],
        )
        self.fan_alert_label.pack(anchor="w", padx=18, pady=(0, 12))

    def _build_bottom_tabs(self) -> None:
        self.bottom_tabs = ctk.CTkTabview(self._content, fg_color=COLORS["bg"], height=360)
        self.bottom_tabs.grid(row=4, column=0, sticky="nsew", padx=20, pady=(0, 12))
        self.bottom_tabs.add("传感器")
        self.bottom_tabs.add("历史与日志")

        sensor_tab = self.bottom_tabs.tab("传感器")
        sensor_tab.grid_columnconfigure(0, weight=1)
        sensor_tab.grid_rowconfigure(0, weight=1)
        self._build_sensor_table(sensor_tab)

        history_tab = self.bottom_tabs.tab("历史与日志")
        history_tab.grid_columnconfigure(0, weight=1)
        history_tab.grid_rowconfigure(0, weight=1)
        self.history_panel = HistoryPanel(history_tab, self.history_store)
        self.history_panel.grid(row=0, column=0, sticky="nsew")

    def _build_sensor_table(self, parent) -> None:
        table_wrap = tk.Frame(parent, bg=COLORS["bg"])
        table_wrap.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        table_wrap.grid_columnconfigure(0, weight=1)
        table_wrap.grid_rowconfigure(0, weight=1)

        columns = (
            "name",
            "value",
            "unit",
            "status",
            "fault_min",
            "warning_min",
            "warning_max",
            "fault_max",
        )
        self.sensor_tree = ttk.Treeview(
            table_wrap,
            columns=columns,
            show="headings",
            height=8,
        )
        headings = {
            "name": "名称",
            "value": "数值",
            "unit": "单位",
            "status": "状态",
            "fault_min": "故障下限",
            "warning_min": "警告下限",
            "warning_max": "警告上限",
            "fault_max": "故障上限",
        }
        widths = {
            "name": 220,
            "value": 90,
            "unit": 70,
            "status": 100,
            "fault_min": 90,
            "warning_min": 90,
            "warning_max": 90,
            "fault_max": 90,
        }
        for column in columns:
            self.sensor_tree.heading(column, text=headings[column])
            self.sensor_tree.column(column, width=widths[column], anchor="w")

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=COLORS["surface_alt"],
            fieldbackground=COLORS["surface_alt"],
            foreground=COLORS["text"],
            borderwidth=0,
            rowheight=28,
            font=FONTS["small"],
        )
        style.configure(
            "Treeview.Heading",
            background=COLORS["border"],
            foreground=COLORS["text"],
            relief="flat",
            font=("Segoe UI", 11, "bold"),
        )
        style.map("Treeview", background=[("selected", COLORS["accent"])])
        self.sensor_tree.tag_configure("ok", foreground=COLORS["success"])
        self.sensor_tree.tag_configure("warning", foreground=COLORS["warning"])
        self.sensor_tree.tag_configure("critical", foreground=COLORS["danger"])
        self.sensor_tree.tag_configure("unknown", foreground=COLORS["muted"])

        scrollbar = ttk.Scrollbar(table_wrap, orient="vertical", command=self.sensor_tree.yview)
        self.sensor_tree.configure(yscrollcommand=scrollbar.set)
        self.sensor_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _rule_row(
        self,
        parent: ctk.CTkFrame,
        prefix: str,
        middle: str,
        suffix: str | None,
    ) -> tuple[ctk.CTkEntry, ctk.CTkEntry | None]:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=6)
        ctk.CTkLabel(row, text=prefix, font=FONTS["body"], text_color=COLORS["muted"]).pack(
            side="left"
        )
        entry = ctk.CTkEntry(
            row,
            width=60,
            fg_color=COLORS["surface_alt"],
            border_color=COLORS["border"],
        )
        entry.pack(side="left", padx=8)
        ctk.CTkLabel(row, text=middle, font=FONTS["body"], text_color=COLORS["muted"]).pack(
            side="left"
        )
        speed_entry: ctk.CTkEntry | None = None
        if suffix:
            speed_entry = ctk.CTkEntry(
                row,
                width=60,
                fg_color=COLORS["surface_alt"],
                border_color=COLORS["border"],
            )
            speed_entry.pack(side="left", padx=8)
            ctk.CTkLabel(row, text=suffix, font=FONTS["body"], text_color=COLORS["muted"]).pack(
                side="left"
            )
        return entry, speed_entry

    def _build_status_bar(self) -> None:
        bar = ctk.CTkFrame(self, fg_color=COLORS["surface"], corner_radius=12, height=42)
        bar.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 12))
        self.footer_label = ctk.CTkLabel(
            bar,
            text="就绪",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        )
        self.footer_label.pack(side="left", padx=16, pady=10)

    def _load_config_to_ui(self) -> None:
        cfg = self.app_config
        self.ip_entry.insert(0, cfg.ipmi.ip)
        self.user_entry.insert(0, cfg.ipmi.user)
        self.password_entry.insert(0, cfg.ipmi.password)

        thermo = cfg.thermostat
        cpu = thermo.cpu
        self.promax_entry.insert(0, str(cpu.promax))
        self.max_entry.insert(0, str(cpu.max_temp))
        self.maxz_entry.insert(0, str(cpu.maxz))
        self.min_entry.insert(0, str(cpu.min_temp))
        self.minz_entry.insert(0, str(cpu.minz))
        self.interval_entry.insert(0, str(thermo.interval))

        saved_mode = cfg.mode if cfg.mode in {"auto", "thermostat", "manual"} else "auto"
        self.active_mode = saved_mode
        if saved_mode == "manual":
            self.ui_mode_var.set("manual")
        else:
            self.ui_mode_var.set("thermostat")
        self._update_control_panel_visibility()
        self._update_active_mode_label()
        self.use_cpu_var.set(cpu.enabled)
        self.use_inlet_var.set(thermo.inlet.enabled)
        self.use_exhaust_var.set(thermo.exhaust.enabled)

        self.inlet_max_entry.insert(0, str(thermo.inlet.max_temp))
        self.inlet_maxz_entry.insert(0, str(thermo.inlet.maxz))
        self.inlet_min_entry.insert(0, str(thermo.inlet.min_temp))
        self.inlet_minz_entry.insert(0, str(thermo.inlet.minz))
        self.exhaust_max_entry.insert(0, str(thermo.exhaust.max_temp))
        self.exhaust_maxz_entry.insert(0, str(thermo.exhaust.maxz))
        self.exhaust_min_entry.insert(0, str(thermo.exhaust.min_temp))
        self.exhaust_minz_entry.insert(0, str(thermo.exhaust.minz))

        autostart_on = cfg.autostart if autostart_is_supported() else False
        if autostart_is_supported() and autostart_on != autostart_is_enabled():
            try:
                set_autostart_enabled(autostart_on)
            except OSError:
                autostart_on = autostart_is_enabled()
        self.autostart_var.set(autostart_on)
        self.app_config.autostart = autostart_on
        self.auto_monitor_var.set(cfg.auto_monitor)
        self.app_config.auto_monitor = cfg.auto_monitor
        self.silent_start_var.set(cfg.silent_start)
        self.app_config.silent_start = cfg.silent_start

        self.history_panel.refresh_from_store()

    def _refresh_ipmi_status(self) -> None:
        client = self._build_client()
        if client.is_available():
            self.ipmi_status_label.configure(
                text=f"ipmitool 已就绪：{client.ipmitool_display_path()}",
                text_color=COLORS["success"],
            )
        else:
            self.ipmi_status_label.configure(
                text=(
                    f"未找到 ipmitool：{client.ipmitool_display_path()}\n"
                    "请将 ipmitool.exe 放到 Dell/SysMgt/bmc/ 目录下。"
                ),
                text_color=COLORS["warning"],
            )

    def _build_client(self) -> IpmiClient:
        return IpmiClient(
            ip=self.ip_entry.get().strip(),
            user=self.user_entry.get().strip(),
            password=self.password_entry.get(),
        )

    def _build_controller(self) -> FanController:
        return FanController(self._build_client())

    def _current_thermostat_config(self) -> ThermostatConfig:
        cpu = SourceThermostatConfig(
            enabled=self.use_cpu_var.get(),
            promax=int(self.promax_entry.get()),
            max_temp=int(self.max_entry.get()),
            min_temp=int(self.min_entry.get()),
            maxz=int(self.maxz_entry.get()),
            minz=int(self.minz_entry.get()),
        )
        inlet = SourceThermostatConfig(
            enabled=self.use_inlet_var.get(),
            promax=self.app_config.thermostat.inlet.promax,
            max_temp=int(self.inlet_max_entry.get()),
            min_temp=int(self.inlet_min_entry.get()),
            maxz=int(self.inlet_maxz_entry.get()),
            minz=int(self.inlet_minz_entry.get()),
        )
        exhaust = SourceThermostatConfig(
            enabled=self.use_exhaust_var.get(),
            promax=self.app_config.thermostat.exhaust.promax,
            max_temp=int(self.exhaust_max_entry.get()),
            min_temp=int(self.exhaust_min_entry.get()),
            maxz=int(self.exhaust_maxz_entry.get()),
            minz=int(self.exhaust_minz_entry.get()),
        )
        return ThermostatConfig(
            cpu=cpu,
            inlet=inlet,
            exhaust=exhaust,
            interval=max(3, int(self.interval_entry.get() or "10")),
        )

    def _persist_config(self) -> None:
        self.app_config.ipmi.ip = self.ip_entry.get().strip()
        self.app_config.ipmi.user = self.user_entry.get().strip()
        self.app_config.ipmi.password = self.password_entry.get()
        self.app_config.thermostat = self._current_thermostat_config()
        self.app_config.mode = self.active_mode
        self.app_config.autostart = self.autostart_var.get()
        self.app_config.auto_monitor = self.auto_monitor_var.get()
        self.app_config.silent_start = self.silent_start_var.get()
        self.config_manager.save(self.app_config)

    def _record_event(self, level: str, message: str) -> None:
        if not self.app_config.logging.enabled:
            return
        key = f"{level}:{message}"
        if key in self._last_event_messages:
            return
        self._last_event_messages.add(key)
        if len(self._last_event_messages) > 200:
            self._last_event_messages.clear()
        self.history_store.add_event(level, message)

    def _set_footer(self, text: str) -> None:
        self.footer_label.configure(text=text)

    def _set_status_badge(self, monitoring: bool) -> None:
        if monitoring:
            self.status_badge.configure(text="● 监听中", text_color=COLORS["success"])
            self.monitor_btn.configure(text="停止监听", fg_color=COLORS["danger"], hover_color="#d94848")
        else:
            self.status_badge.configure(text="● 未监听", text_color=COLORS["muted"])
            self.monitor_btn.configure(text="开始监听", fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"])
        self._update_tray_title()

    def _update_tray_title(self) -> None:
        status = "监听中" if self._monitoring else "未监听"
        hidden = self.state() == "withdrawn"
        suffix = f" · {status}" + (" · 后台" if hidden else "")
        self._tray.update_title(f"{APP_TITLE}{suffix}")

    def _show_from_tray(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()
        self.attributes("-topmost", True)
        self.after(100, lambda: self.attributes("-topmost", False))
        self._update_tray_title()

    def _should_start_in_background(self) -> bool:
        return self._start_minimized or self.silent_start_var.get()

    def _apply_startup_options(self) -> None:
        background = self._should_start_in_background()
        if background:
            self.withdraw()
            self._update_tray_title()
        if self.auto_monitor_var.get() and not self._monitoring:
            self._start_monitoring()
            if background:
                self._set_footer("已静默启动到托盘，监听已自动启动")
            else:
                self._set_footer("监听已自动启动")
        elif background:
            self._set_footer("已静默启动到托盘")

    def _on_autostart_toggle(self) -> None:
        enabled = self.autostart_var.get()
        if enabled:
            self.silent_start_var.set(True)
            self.auto_monitor_var.set(True)
        try:
            set_autostart_enabled(enabled)
        except OSError as exc:
            self.autostart_var.set(not enabled)
            messagebox.showerror("开机自启动", str(exc))
            return
        self.app_config.autostart = enabled
        self.app_config.silent_start = self.silent_start_var.get()
        self.app_config.auto_monitor = self.auto_monitor_var.get()
        self._persist_config()
        if enabled:
            self._set_footer("已启用开机自启动，并已勾选静默启动与自动监听")
        else:
            self._set_footer("已关闭开机自启动")

    def _on_silent_start_toggle(self) -> None:
        self.app_config.silent_start = self.silent_start_var.get()
        self._persist_config()
        if self.silent_start_var.get():
            self._set_footer("已启用：下次启动将直接进入托盘后台")
        else:
            self._set_footer("已关闭：下次启动将显示主窗口")

    def _on_auto_monitor_toggle(self) -> None:
        self.app_config.auto_monitor = self.auto_monitor_var.get()
        self._persist_config()
        if self.auto_monitor_var.get():
            self._set_footer("已启用：程序启动后将自动开始监听")
        else:
            self._set_footer("已关闭：程序启动后需手动开始监听")

    def _confirm_quit(self) -> None:
        if not messagebox.askyesno(
            "退出程序",
            "确定要退出吗？\n\n退出后将停止监听，程序不再在后台运行。",
        ):
            return
        self._quit_app()

    def _on_close(self) -> None:
        if self._quitting:
            return
        self._persist_config()
        self.withdraw()
        self._update_tray_title()
        self._tray.notify(
            "已最小化到系统托盘",
            "程序在后台继续运行；双击托盘图标或再次运行程序可打开窗口。",
        )

    def _quit_app(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._stop_monitoring()
        self._persist_config()
        self._tray.stop()
        self.destroy()

    def _on_manual_slider(self, value: float) -> None:
        self.manual_value_label.configure(text=f"{int(value)}%")

    def _save_thermostat_params(self) -> None:
        try:
            self._current_thermostat_config()
        except ValueError:
            messagebox.showerror("参数错误", "请填写有效的温控数值。")
            return
        self._persist_config()
        self._set_footer("温控参数已保存（尚未切换生效模式）")

    def _apply_thermostat_mode(self) -> None:
        try:
            self._current_thermostat_config()
        except ValueError:
            messagebox.showerror("参数错误", "请填写有效的温控数值。")
            return

        def worker() -> None:
            self._build_controller().reset_last_target()

        def on_success(_: None) -> None:
            self.active_mode = "thermostat"
            self._persist_config()
            self._update_active_mode_label()
            self._record_event("info", "已切换为恒温调速模式")
            self._set_footer("恒温调速模式已生效，监听时将自动调节风扇")

        self._run_in_background(worker, on_success, "应用恒温模式失败", suppress_success=False)

    def _apply_manual_mode(self) -> None:
        percent = int(self.manual_slider.get())

        def worker():
            result = self._build_controller().set_manual_speed(percent)
            if not result.ok:
                raise RuntimeError(result.message)
            return result

        def on_success(result) -> None:
            self.active_mode = "manual"
            self.ui_mode_var.set("manual")
            self._update_control_panel_visibility()
            self._persist_config()
            self._update_active_mode_label()
            self._record_event("info", result.message)
            self._set_footer(f"手动模式已生效：{result.message}")

        self._run_in_background(worker, on_success, "应用手动模式失败")

    def _reset_to_auto_mode(self) -> None:
        def worker() -> None:
            result = self._build_controller().reset_to_auto()
            if not result.ok:
                raise RuntimeError(result.message)

        def on_success(_: None) -> None:
            self.active_mode = "auto"
            self._persist_config()
            self._update_active_mode_label()
            self._record_event("info", "已恢复 iDRAC 自动调速")
            self._set_footer("已恢复 iDRAC 自动调速")

        self._run_in_background(worker, on_success, "恢复自动失败")

    def _save_connection(self) -> None:
        self._persist_config()
        self._refresh_ipmi_status()
        self._set_footer("连接信息已保存")

    def _open_idrac(self) -> None:
        ip = self.ip_entry.get().strip()
        if not ip:
            messagebox.showwarning("提示", "请先填写 IP 地址。")
            return
        webbrowser.open(f"https://{ip}")

    def _toggle_monitoring(self) -> None:
        if self._monitoring:
            self._stop_monitoring()
        else:
            self._start_monitoring()

    def _start_monitoring(self) -> None:
        client = self._build_client()
        if not client.is_available():
            messagebox.showerror(
                "无法启动",
                f"未找到 ipmitool：\n{client.ipmitool_display_path()}",
            )
            return

        self._persist_config()
        self._monitoring = True
        self._stop_event.clear()
        self._set_status_badge(True)
        self._set_footer("监听已启动")

        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()

    def _stop_monitoring(self) -> None:
        self._monitoring = False
        self._stop_event.set()
        self._set_status_badge(False)
        self._set_footer("监听已停止")

    def _monitor_loop(self) -> None:
        controller = self._build_controller()
        consecutive_failures = 0
        while self._monitoring and not self._stop_event.is_set():
            recovering = consecutive_failures > 0
            try:
                self._poll_once(controller, force_reapply=recovering)
            except Exception as exc:  # noqa: BLE001 - 保持监听线程存活，等待 iDRAC 就绪
                consecutive_failures += 1
                err_msg = str(exc) or "读取传感器失败"
                self.after(
                    0,
                    lambda m=err_msg, n=consecutive_failures: self._on_poll_failure(m, n),
                )
            else:
                if consecutive_failures > 0:
                    self.after(0, self._on_poll_recovered)
                consecutive_failures = 0

            interval = max(3, int(self.interval_entry.get() or "10"))
            if consecutive_failures > 0:
                interval = min(interval, 5)
            if self._stop_event.wait(interval):
                break

    def _on_poll_failure(self, message: str, attempt: int) -> None:
        if attempt == 1:
            self._set_footer(f"读取失败，正在重试…（{message}）")
            self._record_event("warning", f"读取传感器失败（将自动重试）: {message}")
        elif attempt % 12 == 0:
            self._set_footer(f"仍无法连接 iDRAC，继续重试…（{message}）")

    def _on_poll_recovered(self) -> None:
        mode_hint = ""
        if self.active_mode == "thermostat":
            mode_hint = "，已重新应用恒温调速"
        elif self.active_mode == "manual":
            mode_hint = "，已重新应用手动转速"
        self._set_footer(f"传感器读取已恢复{mode_hint}")
        self._record_event("info", f"传感器读取已恢复{mode_hint}")

    def _refresh_once(self) -> None:
        self._run_in_background(
            lambda: self._poll_once(self._build_controller(), from_button=True),
            success=lambda _: None,
            error_title="刷新失败",
            suppress_success=True,
        )

    def _poll_once(
        self,
        controller: FanController,
        from_button: bool = False,
        *,
        force_reapply: bool = False,
    ) -> None:
        result = controller.refresh_sensors()
        if not result.ok:
            raise RuntimeError(result.stderr or "读取传感器失败")

        readings = parse_sensors(result.stdout)
        sdr_output = None
        sdr_result = controller.refresh_sdr_temperature()
        if sdr_result.ok:
            sdr_output = sdr_result.stdout

        cpu_temps = pick_cpu_temperatures(readings, sdr_output=sdr_output)
        ambient_temps = pick_ambient_temperatures(readings)
        fan_readings = pick_fan_readings(
            readings,
            min_rpm=float(self.app_config.monitoring.fan_min_rpm),
        )
        fan_avg = average_fan_rpm(fan_readings)
        thermo = self._current_thermostat_config()
        multi_decision = calculate_multi_source_fan_speed(readings, cpu_temps, thermo)

        decision_text = ""
        apply_message = ""
        fan_target: str | None = None

        if force_reapply and self.active_mode in ("thermostat", "manual"):
            controller.reset_last_target()

        if self.active_mode == "thermostat":
            decision_text = multi_decision.description
            fan_target = (
                str(multi_decision.target) if multi_decision.target is not None else None
            )
            if multi_decision.target is not None:
                apply_result = controller.apply_target(multi_decision.target)
                apply_message = apply_result.message
                if not apply_result.ok:
                    raise RuntimeError(apply_result.message)
                self._record_event("info", apply_result.message)
        elif self.active_mode == "manual":
            if force_reapply:
                percent = int(self.manual_slider.get())
                fan_target = str(percent)
                apply_result = controller.apply_target(percent)
                apply_message = apply_result.message
                decision_text = f"手动模式，已重新下发 {percent}%"
                if not apply_result.ok:
                    raise RuntimeError(apply_result.message)
                self._record_event("info", apply_result.message)
            else:
                decision_text = "当前为手动模式，监听仅记录数据，不会自动改速"
        else:
            decision_text = "当前为 iDRAC 自动模式，程序不会干预风扇转速"

        cpu2 = cpu_temps[1].temperature if len(cpu_temps) > 1 else None
        if self.app_config.logging.enabled:
            self.history_store.add_snapshot(
                cpu_max=multi_decision.snapshot.cpu_max,
                cpu2=cpu2,
                inlet=multi_decision.snapshot.inlet,
                exhaust=multi_decision.snapshot.exhaust,
                fan_target=fan_target,
                fan_avg_rpm=fan_avg,
                decision=decision_text or apply_message or self._active_mode_text(),
            )
            if self.app_config.logging.retention_days > 0:
                self.history_store.prune(self.app_config.logging.retention_days)

        low_fans = [fan.name for fan in fan_readings if fan.low_speed]
        if low_fans:
            self._record_event("warning", f"风扇转速偏低: {', '.join(low_fans)}")

        self.after(
            0,
            lambda: self._update_sensor_ui(
                readings,
                cpu_temps,
                ambient_temps,
                fan_readings,
                decision_text,
                apply_message,
                fan_target,
            ),
        )

        if from_button:
            self.after(0, lambda: self._set_footer("传感器已刷新"))

    def _temp_color(self, temperature: float | None) -> str:
        if temperature is None:
            return COLORS["muted"]
        thermo = self._current_thermostat_config()
        cpu_cfg = thermo.cpu
        if temperature >= cpu_cfg.promax:
            return COLORS["danger"]
        if temperature >= cpu_cfg.max_temp:
            return COLORS["warning"]
        return COLORS["accent"]

    def _render_ambient_temperatures(self, ambient_temps: list[AmbientTemperature]) -> None:
        for child in self.ambient_temps_frame.winfo_children():
            child.destroy()
        if not ambient_temps:
            return
        for ambient in ambient_temps:
            chip = ctk.CTkFrame(
                self.ambient_temps_frame,
                fg_color=COLORS["surface_alt"],
                corner_radius=10,
            )
            chip.pack(side="left", padx=(0, 8), pady=2)
            value = "N/A" if ambient.temperature is None else f"{ambient.temperature:.1f}°C"
            ctk.CTkLabel(
                chip,
                text=f"{ambient.label} {value}",
                font=FONTS["small"],
                text_color=COLORS["info"] if ambient.available else COLORS["muted"],
            ).pack(padx=12, pady=8)

    def _render_fan_readings(self, fan_readings: list[FanReading]) -> None:
        for child in self.fan_frame.winfo_children():
            child.destroy()
        if not fan_readings:
            ctk.CTkLabel(
                self.fan_frame,
                text="暂无风扇数据",
                font=FONTS["small"],
                text_color=COLORS["muted"],
            ).pack(anchor="w")
            self.fan_alert_label.configure(text="")
            return

        for fan in fan_readings:
            color = COLORS["success"]
            if fan.low_speed:
                color = COLORS["danger"]
            elif not fan.available:
                color = COLORS["muted"]
            elif classify_sensor_status(fan.status) != "ok":
                color = COLORS["warning"]

            chip = ctk.CTkFrame(self.fan_frame, fg_color=COLORS["surface_alt"], corner_radius=10)
            chip.pack(side="left", padx=(0, 8))
            rpm_text = "N/A" if fan.rpm is None else f"{int(fan.rpm)} RPM"
            ctk.CTkLabel(
                chip,
                text=fan.name.replace(" RPM", ""),
                font=FONTS["small"],
                text_color=COLORS["muted"],
            ).pack(padx=12, pady=(8, 0))
            ctk.CTkLabel(
                chip,
                text=rpm_text,
                font=("Segoe UI", 16, "bold"),
                text_color=color,
            ).pack(padx=12, pady=(0, 8))

        low_fans = [fan.name for fan in fan_readings if fan.low_speed]
        if low_fans:
            self.fan_alert_label.configure(
                text=f"⚠ 低转速告警: {', '.join(low_fans)}",
                text_color=COLORS["danger"],
            )
        else:
            self.fan_alert_label.configure(text="所有风扇转速正常", text_color=COLORS["success"])

    def _render_cpu_temperatures(self, cpu_temps: list[CpuTemperature]) -> None:
        for child in self.cpu_temps_frame.winfo_children():
            child.destroy()

        if not cpu_temps:
            placeholder = ctk.CTkLabel(
                self.cpu_temps_frame,
                text="--",
                font=FONTS["hero"],
                text_color=COLORS["muted"],
            )
            placeholder.pack(anchor="w", padx=4, pady=4)
            self.temp_summary_label.configure(text="未识别到 CPU 温度传感器")
            return

        for cpu in cpu_temps:
            chip = ctk.CTkFrame(
                self.cpu_temps_frame,
                fg_color=COLORS["surface_alt"],
                corner_radius=12,
            )
            chip.pack(side="left", padx=(0, 8), pady=4)

            ctk.CTkLabel(
                chip,
                text=cpu.label,
                font=FONTS["small"],
                text_color=COLORS["muted"],
            ).pack(padx=14, pady=(10, 0))

            value_text = "N/A" if cpu.temperature is None else f"{cpu.temperature:.1f}°C"
            ctk.CTkLabel(
                chip,
                text=value_text,
                font=("Segoe UI", 24, "bold"),
                text_color=self._temp_color(cpu.temperature),
            ).pack(padx=14, pady=(2, 4))

            ctk.CTkLabel(
                chip,
                text=cpu.name,
                font=("Segoe UI", 10),
                text_color=COLORS["muted"],
            ).pack(padx=14, pady=(0, 10))

        if len(cpu_temps) == 1:
            if cpu_temps[0].available:
                self.temp_summary_label.configure(text=f"传感器：{cpu_temps[0].name}")
            else:
                self.temp_summary_label.configure(
                    text=f"已识别 {cpu_temps[0].name}，但当前读数为 N/A（iDRAC 未返回有效温度）"
                )
            return

        available_count = sum(1 for cpu in cpu_temps if cpu.available)
        hottest = max(
            (cpu for cpu in cpu_temps if cpu.available and cpu.temperature is not None),
            key=lambda item: item.temperature,  # type: ignore[arg-type, return-value]
            default=None,
        )
        if hottest is None:
            self.temp_summary_label.configure(
                text=f"共识别 {len(cpu_temps)} 颗 CPU 传感器，但当前均无有效温度读数"
            )
            return

        self.temp_summary_label.configure(
            text=(
                f"共 {len(cpu_temps)} 颗 CPU（{available_count} 个有效读数）· "
                f"多源温控取综合最高温 {hottest.temperature:.1f}°C（{hottest.label}）"
            )
        )

    def _update_sensor_ui(
        self,
        readings,
        cpu_temps: list[CpuTemperature],
        ambient_temps: list[AmbientTemperature],
        fan_readings: list[FanReading],
        decision_text: str,
        apply_message: str,
        fan_target: str | None,
    ) -> None:
        self._render_cpu_temperatures(cpu_temps)
        self._render_ambient_temperatures(ambient_temps)
        self._render_fan_readings(fan_readings)
        info_parts = [part for part in (decision_text, apply_message) if part]
        self.decision_label.configure(text=" · ".join(info_parts))

        for item in self.sensor_tree.get_children():
            self.sensor_tree.delete(item)
        for reading in readings:
            tag = classify_sensor_status(reading.status)
            self.sensor_tree.insert(
                "",
                "end",
                values=(
                    reading.name,
                    reading.value,
                    reading.unit,
                    reading.status,
                    reading.fault_min,
                    reading.warning_min,
                    reading.warning_max,
                    reading.fault_max,
                ),
                tags=(tag,),
            )

        hours = int(self.history_panel.range_var.get())
        self.history_panel.refresh(
            snapshots=self.history_store.get_snapshots(hours=hours),
            events=self.history_store.get_events(),
        )

    def _run_in_background(
        self,
        worker: Callable,
        success: Callable,
        error_title: str,
        suppress_success: bool = False,
    ) -> None:
        def run() -> None:
            try:
                result = worker()
            except Exception as exc:  # noqa: BLE001 - surface to UI
                self.after(0, lambda: messagebox.showerror(error_title, str(exc)))
                return
            if not suppress_success:
                self.after(0, lambda: success(result))

        threading.Thread(target=run, daemon=True).start()


def run_app(*, start_minimized: bool = False) -> None:
    app_holder: list[MainWindow] = []

    def show_existing() -> None:
        if app_holder:
            app_holder[0].after(0, app_holder[0]._show_from_tray)

    single = SingleInstance(on_show=show_existing)
    if not single.acquire():
        return

    app = MainWindow(start_minimized=start_minimized)
    app_holder.append(app)
    try:
        app.mainloop()
    finally:
        single.release()
