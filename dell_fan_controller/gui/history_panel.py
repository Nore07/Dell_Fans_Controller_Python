"""历史曲线与事件日志面板。"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import customtkinter as ctk
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from dell_fan_controller.gui.theme import COLORS, FONTS
from dell_fan_controller.history_store import HistoryEvent, HistorySnapshot, HistoryStore

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Segoe UI", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


class HistoryPanel(ctk.CTkFrame):
    def __init__(self, master, history_store: HistoryStore, **kwargs) -> None:
        super().__init__(master, fg_color=COLORS["surface"], corner_radius=16, **kwargs)
        self.history_store = history_store
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        ctk.CTkLabel(
            toolbar,
            text="历史数据",
            font=FONTS["heading"],
            text_color=COLORS["text"],
        ).pack(side="left")

        self.range_var = tk.StringVar(value="24")
        ctk.CTkOptionMenu(
            toolbar,
            values=["6", "12", "24", "72"],
            variable=self.range_var,
            width=90,
            command=lambda _: self.refresh_from_store(),
        ).pack(side="right")
        ctk.CTkLabel(
            toolbar,
            text="时间范围（小时）",
            font=FONTS["small"],
            text_color=COLORS["muted"],
        ).pack(side="right", padx=(0, 8))

        body = ctk.CTkTabview(self, fg_color=COLORS["surface_alt"])
        body.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        body.add("历史曲线")
        body.add("运行日志")

        chart_tab = body.tab("历史曲线")
        chart_tab.grid_columnconfigure(0, weight=1)
        chart_tab.grid_rowconfigure(0, weight=1)

        self.figure = Figure(figsize=(8, 3.2), dpi=100, facecolor=COLORS["surface_alt"])
        self.ax = self.figure.add_subplot(111)
        self._style_axes()
        self.canvas = FigureCanvasTkAgg(self.figure, master=chart_tab)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

        log_tab = body.tab("运行日志")
        log_tab.grid_columnconfigure(0, weight=1)
        log_tab.grid_rowconfigure(0, weight=1)
        log_wrap = tk.Frame(log_tab, bg=COLORS["surface_alt"])
        log_wrap.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        log_wrap.grid_columnconfigure(0, weight=1)
        log_wrap.grid_rowconfigure(0, weight=1)

        self.log_tree = ttk.Treeview(
            log_wrap,
            columns=("time", "level", "message"),
            show="headings",
            height=10,
        )
        self.log_tree.heading("time", text="时间")
        self.log_tree.heading("level", text="级别")
        self.log_tree.heading("message", text="消息")
        self.log_tree.column("time", width=150, anchor="w")
        self.log_tree.column("level", width=70, anchor="w")
        self.log_tree.column("message", width=620, anchor="w")
        scrollbar = ttk.Scrollbar(log_wrap, orient="vertical", command=self.log_tree.yview)
        self.log_tree.configure(yscrollcommand=scrollbar.set)
        self.log_tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        self.log_tree.tag_configure("warning", foreground=COLORS["warning"])
        self.log_tree.tag_configure("error", foreground=COLORS["danger"])
        self.log_tree.tag_configure("info", foreground=COLORS["info"])

    def _style_axes(self) -> None:
        self.ax.set_facecolor(COLORS["surface_alt"])
        self.ax.tick_params(colors=COLORS["muted"], labelsize=9)
        for spine in self.ax.spines.values():
            spine.set_color(COLORS["border"])
        self.ax.set_xlabel("采样序号", color=COLORS["muted"], fontsize=10)
        self.ax.set_ylabel("数值", color=COLORS["muted"], fontsize=10)
        self.ax.grid(True, color=COLORS["border"], alpha=0.35, linestyle="--")

    def refresh_from_store(self) -> None:
        hours = int(self.range_var.get())
        self.refresh(
            snapshots=self.history_store.get_snapshots(hours=hours),
            events=self.history_store.get_events(),
        )

    def refresh(
        self,
        snapshots: list[HistorySnapshot] | None = None,
        events: list[HistoryEvent] | None = None,
    ) -> None:
        if snapshots is not None:
            self._render_chart(snapshots)
        if events is not None:
            self._render_events(events)

    def _render_chart(self, snapshots: list[HistorySnapshot]) -> None:
        self.ax.clear()
        self._style_axes()
        if not snapshots:
            self.ax.text(
                0.5,
                0.5,
                "暂无历史数据，开启监听后会自动记录",
                ha="center",
                va="center",
                color=COLORS["muted"],
                transform=self.ax.transAxes,
            )
            self.canvas.draw_idle()
            return

        x_values = list(range(len(snapshots)))
        cpu_values = [item.cpu_max for item in snapshots]
        inlet_values = [item.inlet for item in snapshots]
        exhaust_values = [item.exhaust for item in snapshots]
        fan_values = [
            float(item.fan_target) if item.fan_target and item.fan_target.isdigit() else None
            for item in snapshots
        ]

        self.ax.plot(x_values, cpu_values, label="CPU 最高温", color=COLORS["accent"], linewidth=2)
        self.ax.plot(x_values, inlet_values, label="进风", color=COLORS["info"], linewidth=1.5)
        self.ax.plot(x_values, exhaust_values, label="排风", color=COLORS["warning"], linewidth=1.5)
        self.ax.plot(x_values, fan_values, label="目标转速 %", color=COLORS["success"], linewidth=1.5, linestyle="--")
        self.ax.legend(facecolor=COLORS["surface"], edgecolor=COLORS["border"], labelcolor=COLORS["text"], fontsize=9)
        self.canvas.draw_idle()

    def _render_events(self, events: list[HistoryEvent]) -> None:
        for item in self.log_tree.get_children():
            self.log_tree.delete(item)
        for event in events:
            tag = "info"
            if event.level in {"warning", "warn"}:
                tag = "warning"
            elif event.level in {"error", "critical"}:
                tag = "error"
            self.log_tree.insert(
                "",
                "end",
                values=(event.timestamp, event.level.upper(), event.message),
                tags=(tag,),
            )
