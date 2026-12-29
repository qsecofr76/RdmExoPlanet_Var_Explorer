import csv
import math
import sys
from datetime import datetime, timedelta

from PyQt6.QtCore import QDate, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.dates as mdates

from astro_calc import (
    BRIGHT_STARS,
    DEFAULT_LAT,
    DEFAULT_LOCATION,
    DEFAULT_LON,
    alt_az,
    compute_fast_variables,
    compute_sunset,
    compute_transits,
    dt_to_jd,
    load_catalog,
)


DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0f141e;
    color: #e2e8f0;
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 13px;
}
QFrame#card {
    background-color: #171f2e;
    border: 1px solid #263248;
    border-radius: 8px;
}
QLabel#title {
    font-size: 20px;
    font-weight: 700;
    color: #38bdf8;
}
QLabel#subtitle {
    font-size: 12px;
    color: #94a3b8;
}
QLabel#sectionTitle {
    font-size: 14px;
    font-weight: 600;
    color: #7dd3fc;
}
QLineEdit, QDoubleSpinBox, QDateEdit {
    background-color: #0f141e;
    border: 1px solid #334155;
    border-radius: 5px;
    padding: 5px 8px;
    color: #f1f5f9;
}
QLineEdit:focus, QDoubleSpinBox:focus, QDateEdit:focus {
    border: 1px solid #38bdf8;
}
QPushButton {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 14px;
    color: #f1f5f9;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #283548;
    border-color: #38bdf8;
}
QPushButton#primary {
    background-color: #0284c7;
    border: 1px solid #0ea5e9;
    color: #ffffff;
}
QPushButton#primary:hover {
    background-color: #0369a1;
}
QTableWidget {
    background-color: #131a27;
    alternate-background-color: #182233;
    gridline-color: #233046;
    border: 1px solid #263248;
    border-radius: 6px;
    selection-background-color: #0369a1;
    selection-color: #ffffff;
}
QHeaderView::section {
    background-color: #1b2538;
    color: #7dd3fc;
    padding: 6px;
    border: none;
    border-right: 1px solid #263248;
    border-bottom: 1px solid #263248;
    font-weight: 600;
}
QStatusBar {
    background-color: #0b0f17;
    color: #94a3b8;
    border-top: 1px solid #1e293b;
}
QCheckBox {
    spacing: 6px;
}
QTabWidget::pane {
    border: 1px solid #263248;
    border-radius: 6px;
    background-color: #0f141e;
}
QTabBar::tab {
    background-color: #171f2e;
    color: #94a3b8;
    padding: 8px 18px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    border: 1px solid #263248;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #0284c7;
    color: #ffffff;
    border-color: #0ea5e9;
}
QTabBar::tab:hover:!selected {
    background-color: #1e293b;
    color: #e2e8f0;
}
"""


class NumericTableItem(QTableWidgetItem):
    """QTableWidgetItem that sorts by a numeric key rather than display text."""

    def __init__(self, text: str, sort_val: float):
        super().__init__(text)
        self._sort_val = sort_val
        self.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

    def __lt__(self, other):
        if isinstance(other, NumericTableItem):
            return self._sort_val < other._sort_val
        return super().__lt__(other)


class CatalogLoaderThread(QThread):
    finished = pyqtSignal(dict, bool)
    error = pyqtSignal(str)

    def __init__(self, force_refresh: bool = False):
        super().__init__()
        self.force_refresh = force_refresh

    def run(self):
        try:
            data, downloaded = load_catalog(force_refresh=self.force_refresh)
            self.finished.emit(data, downloaded)
        except Exception as e:
            self.error.emit(str(e))


class AltitudeCanvas(FigureCanvas):
    def __init__(self, parent=None):
        self.fig = Figure(figsize=(6, 2.4), dpi=100, facecolor="#171f2e")
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self.setParent(parent)
        self._style_empty()

    def _style_empty(self):
        self.ax.clear()
        self.ax.set_facecolor("#0f141e")
        self.ax.text(
            0.5,
            0.5,
            "Seleziona un pianeta dalla tabella per vedere la curva di altezza",
            color="#64748b",
            ha="center",
            va="center",
            transform=self.ax.transAxes,
            fontsize=10,
        )
        self.ax.set_xticks([])
        self.ax.set_yticks([])
        for spine in self.ax.spines.values():
            spine.set_color("#263248")
        self.fig.tight_layout()
        self.draw()

    def plot_transit(self, transit: dict, win_start, win_end, lat: float, lon: float, min_alt: float):
        self.ax.clear()
        self.ax.set_facecolor("#0f141e")

        # Build time grid across the night
        total_min = int((win_end - win_start).total_seconds() // 60)
        step = max(5, total_min // 80)
        times = [win_start + timedelta(minutes=m) for m in range(0, total_min + 1, step)]
        alts = []
        for t in times:
            a, _ = alt_az(transit["ra_deg"], transit["dec_deg"], dt_to_jd(t), lat, lon)
            alts.append(a)

        self.ax.plot(times, alts, color="#38bdf8", linewidth=2, label="Altezza target")
        self.ax.axhline(min_alt, color="#f59e0b", linestyle="--", linewidth=1, alpha=0.8, label=f"Min alt ({min_alt:.0f}°)")
        self.ax.axhline(0, color="#ef4444", linestyle=":", linewidth=1, alpha=0.6)

        # Shade transit window
        self.ax.axvspan(
            transit["t_ing_dt"],
            transit["t_egr_dt"],
            color="#22c55e",
            alpha=0.22,
            label="Transito (Ing → Usc)",
        )
        self.ax.axvline(transit["t_mid_dt"], color="#4ade80", linestyle="-", linewidth=1.2, alpha=0.9)

        self.ax.set_ylim(0, 90)
        self.ax.set_xlim(win_start, win_end)
        self.ax.set_ylabel("Altezza (°)", color="#94a3b8", fontsize=9)
        self.ax.set_title(
            f"{transit['name']} — Curva di altezza (ora locale)",
            color="#e2e8f0",
            fontsize=10,
            fontweight="bold",
        )
        self.ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=win_start.tzinfo))
        self.ax.tick_params(colors="#94a3b8", labelsize=8)
        self.ax.grid(True, color="#1e293b", linestyle="-", linewidth=0.7)
        for spine in self.ax.spines.values():
            spine.set_color("#263248")
        self.ax.legend(
            loc="upper right",
            facecolor="#171f2e",
            edgecolor="#334155",
            labelcolor="#e2e8f0",
            fontsize=8,
        )
        self.fig.tight_layout()
        self.draw()


class SkyMapCanvas(FigureCanvas):
    """Polar sky map: Zenith at center, Horizon at outer ring, N top, E left (sky view)."""

    right_clicked = pyqtSignal()

    def __init__(self, parent=None, detailed: bool = False):
        self.detailed = detailed
        figsize = (7.2, 7.2) if detailed else (3.4, 3.4)
        self.fig = Figure(figsize=figsize, dpi=100, facecolor="#171f2e")
        self.ax = self.fig.add_subplot(111, projection="polar")
        super().__init__(self.fig)
        self.setParent(parent)
        self.setToolTip("Tasto destro per aprire la mappa del cielo ingrandita")
        self._style_empty()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.right_clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def _setup_polar(self):
        self.ax.clear()
        self.ax.set_facecolor("#0b101b")
        # North at top, East on the left (counter-clockwise = astronomical sky view looking up)
        self.ax.set_theta_zero_location("N")
        self.ax.set_theta_direction(1)
        self.ax.set_rlim(0, 90)
        if self.detailed:
            self.ax.set_yticks([0, 15, 30, 45, 60, 75, 90])
            self.ax.set_yticklabels(["Z", "75°", "60°", "45°", "30°", "15°", "0°"], color="#94a3b8", fontsize=9)
            self.ax.set_xticks([i * math.pi / 4 for i in range(8)])
            self.ax.set_xticklabels(["N", "NE", "E", "SE", "S", "SO", "O", "NO"], color="#7dd3fc", fontsize=12, fontweight="bold")
        else:
            self.ax.set_yticks([0, 30, 60, 90])
            self.ax.set_yticklabels(["Z", "60°", "30°", "0°"], color="#64748b", fontsize=7)
            self.ax.set_xticks([0, math.pi / 2, math.pi, 3 * math.pi / 2])
            self.ax.set_xticklabels(["N", "E", "S", "O"], color="#7dd3fc", fontsize=10, fontweight="bold")
        self.ax.set_rlabel_position(135)
        self.ax.grid(True, color="#233046", linestyle="--", linewidth=0.8 if self.detailed else 0.7)
        self.ax.spines["polar"].set_color("#334155")
        self.ax.plot([0], [0], marker="+", color="#64748b", markersize=9 if self.detailed else 7)

    def _style_empty(self):
        self._setup_polar()
        self.ax.set_title("Mappa del Cielo (tasto destro per ingrandire)", color="#94a3b8", fontsize=8.5, pad=10)
        self.fig.tight_layout()
        self.draw()

    def plot_track(self, name: str, ra_deg: float, dec_deg: float, t_start, hours: float, lat: float, lon: float):
        self._setup_polar()

        # In detailed mode, plot bright reference stars at mid-window for sky orientation
        if self.detailed:
            t_mid_ref = t_start + timedelta(hours=hours / 2.0)
            jd_ref = dt_to_jd(t_mid_ref)
            for star_name, s_ra, s_dec in BRIGHT_STARS:
                s_alt, s_az = alt_az(s_ra, s_dec, jd_ref, lat, lon)
                if s_alt >= 5.0:
                    th = math.radians(s_az)
                    r = 90.0 - s_alt
                    self.ax.scatter([th], [r], color="#facc15", s=18, alpha=0.55, zorder=2)
                    self.ax.annotate(
                        star_name,
                        xy=(th, r),
                        xytext=(4, 3),
                        textcoords="offset points",
                        color="#94a3b8",
                        fontsize=8,
                        alpha=0.8,
                    )

        steps = int(hours * 12)  # every 5 min
        thetas = []
        rs = []
        for i in range(steps + 1):
            t = t_start + timedelta(minutes=i * 5)
            alt, az = alt_az(ra_deg, dec_deg, dt_to_jd(t), lat, lon)
            if alt >= 0:
                thetas.append(math.radians(az))
                rs.append(90.0 - alt)

        if thetas:
            self.ax.plot(thetas, rs, color="#38bdf8", linewidth=3.2 if self.detailed else 2.4, zorder=4, label="Percorso target")
            for h in range(int(hours) + 1):
                t = t_start + timedelta(hours=h)
                alt, az = alt_az(ra_deg, dec_deg, dt_to_jd(t), lat, lon)
                if alt >= 0:
                    th = math.radians(az)
                    r = 90.0 - alt
                    color = "#22c55e" if h == 0 else ("#f59e0b" if h == int(hours) else "#e2e8f0")
                    size = (85 if h in (0, int(hours)) else 45) if self.detailed else (45 if h in (0, int(hours)) else 24)
                    self.ax.scatter([th], [r], color=color, s=size, zorder=5, edgecolors="#0f141e", linewidths=1.0)
                    label_txt = f"{t.strftime('%H:%M')} ({alt:.0f}°)" if self.detailed else t.strftime("%H:%M")
                    self.ax.annotate(
                        label_txt,
                        xy=(th, r),
                        xytext=(8, 6) if self.detailed else (6, 4),
                        textcoords="offset points",
                        color=color,
                        fontsize=9.5 if self.detailed else 7.5,
                        fontweight="bold" if h in (0, int(hours)) else "normal",
                        bbox=dict(boxstyle="round,pad=0.2", fc="#0f141e", ec=color, alpha=0.85, lw=0.7) if self.detailed else None,
                    )

        t_end = t_start + timedelta(hours=hours)
        title_str = (
            f"{name} — Mappa del Cielo ({t_start.strftime('%H:%M')} → {t_end.strftime('%H:%M')} ora locale)\n"
            f"Zenit al centro • Stelle di riferimento alle {(t_start + timedelta(hours=hours/2)).strftime('%H:%M')}"
            if self.detailed
            else f"{name} ({t_start.strftime('%H:%M')} → {t_end.strftime('%H:%M')}) [Tasto destro]"
        )
        self.ax.set_title(
            title_str,
            color="#e2e8f0",
            fontsize=11 if self.detailed else 8.5,
            fontweight="bold",
            pad=14 if self.detailed else 10,
        )
        self.fig.tight_layout()
        self.draw()


class SkyMapDialog(QDialog):
    """Enlarged resizable polar sky map dialog opened via right-click."""

    def __init__(self, name: str, ra_deg: float, dec_deg: float, ra_str: str, dec_str: str, t_start, hours: float, lat: float, lon: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Mappa del Cielo — {name}")
        self.resize(780, 820)
        self.setStyleSheet(DARK_STYLESHEET)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        self.canvas = SkyMapCanvas(self, detailed=True)
        self.canvas.plot_track(name, ra_deg, dec_deg, t_start, hours, lat, lon)
        layout.addWidget(self.canvas, stretch=1)

        footer = QHBoxLayout()
        info = QLabel(
            f"<b>{name}</b>  |  RA (J2000): <code>{ra_str}</code>  •  Dec (J2000): <code>{dec_str}</code>  |  "
            f"<span style='color:#22c55e;'>● Inizio</span>  <span style='color:#f59e0b;'>● Fine (+{hours:.0f}h)</span>  "
            f"<span style='color:#facc15;'>● Stelle di riferimento</span>"
        )
        footer.addWidget(info)
        footer.addStretch()

        btn_close = QPushButton("Chiudi")
        btn_close.clicked.connect(self.accept)
        footer.addWidget(btn_close)
        layout.addLayout(footer)


class RDMExoPlanetExplorer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RDM ExoPlanet Explorer — Pianificatore Transiti")
        self.resize(1340, 820)

        self.catalog = {}
        self.current_results = []
        self.fast_var_results = []
        self.win_start = None
        self.win_end = None
        self.fv_t_start = None
        self.fv_sunset = None

        self._build_ui()
        self.setStyleSheet(DARK_STYLESHEET)
        self._load_catalog_async(force_refresh=False)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(14, 14, 14, 10)
        main_layout.setSpacing(10)

        # Header
        header_layout = QHBoxLayout()
        title_box = QVBoxLayout()
        lbl_title = QLabel("RDM ExoPlanet Explorer")
        lbl_title.setObjectName("title")
        self.lbl_subtitle = QLabel(
            f"Effemeridi ExoClock • Osservatorio preimpostato: {DEFAULT_LOCATION} ({DEFAULT_LAT:.4f}° N, {DEFAULT_LON:.4f}° E)"
        )
        self.lbl_subtitle.setObjectName("subtitle")
        title_box.addWidget(lbl_title)
        title_box.addWidget(self.lbl_subtitle)
        header_layout.addLayout(title_box)
        header_layout.addStretch()

        self.btn_refresh = QPushButton("Aggiorna Catalogo ExoClock")
        self.btn_refresh.clicked.connect(lambda: self._load_catalog_async(force_refresh=True))
        self.btn_export = QPushButton("Esporta CSV")
        self.btn_export.clicked.connect(self._export_csv)
        header_layout.addWidget(self.btn_refresh)
        header_layout.addWidget(self.btn_export)
        main_layout.addLayout(header_layout)

        # Controls Card
        controls_card = QFrame()
        controls_card.setObjectName("card")
        grid = QGridLayout(controls_card)
        grid.setContentsMargins(12, 10, 12, 10)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)

        # Row 0: Location & Date
        grid.addWidget(QLabel("Latitudine (°N):"), 0, 0)
        self.spin_lat = QDoubleSpinBox()
        self.spin_lat.setRange(-90.0, 90.0)
        self.spin_lat.setDecimals(4)
        self.spin_lat.setValue(DEFAULT_LAT)
        grid.addWidget(self.spin_lat, 0, 1)

        grid.addWidget(QLabel("Longitudine (°E):"), 0, 2)
        self.spin_lon = QDoubleSpinBox()
        self.spin_lon.setRange(-180.0, 180.0)
        self.spin_lon.setDecimals(4)
        self.spin_lon.setValue(DEFAULT_LON)
        grid.addWidget(self.spin_lon, 0, 3)

        grid.addWidget(QLabel("Notte del:"), 0, 4)
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd/MM/yyyy")
        now = datetime.now()
        # If it's after midnight (00:00 - 06:00), default to yesterday's night
        default_date = now - timedelta(days=1) if now.hour < 6 else now
        self.date_edit.setDate(QDate(default_date.year, default_date.month, default_date.day))
        grid.addWidget(self.date_edit, 0, 5)

        btn_tonight = QPushButton("Stanotte")
        btn_tonight.clicked.connect(self._set_tonight)
        grid.addWidget(btn_tonight, 0, 6)

        self.btn_calc = QPushButton("Calcola Transiti")
        self.btn_calc.setObjectName("primary")
        self.btn_calc.clicked.connect(self._recalculate)
        grid.addWidget(self.btn_calc, 0, 7)

        # Row 1: Filters
        grid.addWidget(QLabel("Profondità min (mmag):"), 1, 0)
        self.spin_depth = QDoubleSpinBox()
        self.spin_depth.setRange(0.0, 200.0)
        self.spin_depth.setDecimals(1)
        self.spin_depth.setValue(10.0)
        grid.addWidget(self.spin_depth, 1, 1)

        grid.addWidget(QLabel("Mag max (V/G):"), 1, 2)
        self.spin_mag = QDoubleSpinBox()
        self.spin_mag.setRange(1.0, 22.0)
        self.spin_mag.setDecimals(1)
        self.spin_mag.setValue(15.0)
        grid.addWidget(self.spin_mag, 1, 3)

        grid.addWidget(QLabel("Altezza min (°):"), 1, 4)
        self.spin_alt = QDoubleSpinBox()
        self.spin_alt.setRange(0.0, 85.0)
        self.spin_alt.setDecimals(0)
        self.spin_alt.setValue(20.0)
        grid.addWidget(self.spin_alt, 1, 5)

        self.chk_complete = QCheckBox("Solo transiti completi")
        self.chk_complete.setChecked(False)
        grid.addWidget(self.chk_complete, 1, 6)

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Cerca pianeta (es. WASP-76)...")
        self.txt_search.textChanged.connect(self._populate_table)
        grid.addWidget(self.txt_search, 1, 7)

        main_layout.addWidget(controls_card)

        # Tabs: 1) Transiti Esopianeti, 2) Variabili Rapide (tipo DY Peg)
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs, stretch=1)

        # ================= TAB 1: TRANSIITI ESOPIANETI =================
        tab_exo = QWidget()
        tab_exo_layout = QVBoxLayout(tab_exo)
        tab_exo_layout.setContentsMargins(6, 6, 6, 6)

        splitter = QSplitter(Qt.Orientation.Vertical)

        # Table
        self.table = QTableWidget()
        self.columns = [
            "Pianeta",
            "Profondità\n(mmag / %)",
            "Mag\n(V/G)",
            "Ingresso\n(Locale)",
            "Metà\n(Locale)",
            "Uscita\n(Locale)",
            "Durata\nTransito",
            "Periodo\n(giorni)",
            "Altezza\n(Ing / Metà / Usc)",
            "RA (J2000)",
            "Dec (J2000)",
            "Nome\nSeestar",
        ]
        self.table.setColumnCount(len(self.columns))
        self.table.setHorizontalHeaderLabels(self.columns)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_exo_table_right_click)
        splitter.addWidget(self.table)

        # Detail Card
        detail_card = QFrame()
        detail_card.setObjectName("card")
        detail_layout = QHBoxLayout(detail_card)
        detail_layout.setContentsMargins(12, 10, 12, 10)
        detail_layout.setSpacing(12)

        # Left info panel
        info_box = QVBoxLayout()
        self.lbl_det_title = QLabel("Dettagli Pianeta")
        self.lbl_det_title.setObjectName("sectionTitle")
        info_box.addWidget(self.lbl_det_title)

        self.lbl_det_body = QLabel(
            "Seleziona un transito nella tabella per visualizzare tutti i dettagli,\n"
            "la curva di altezza notturna, la mappa del cielo e copiare le coordinate J2000."
        )
        self.lbl_det_body.setWordWrap(True)
        self.lbl_det_body.setStyleSheet("color: #cbd5e1; line-height: 1.4;")
        info_box.addWidget(self.lbl_det_body)

        btn_row = QHBoxLayout()
        self.btn_copy_radec = QPushButton("Copia RA / Dec (J2000)")
        self.btn_copy_radec.setEnabled(False)
        self.btn_copy_radec.clicked.connect(self._copy_selected_radec)
        btn_row.addWidget(self.btn_copy_radec)
        btn_row.addStretch()
        info_box.addLayout(btn_row)
        info_box.addStretch()

        info_widget = QWidget()
        info_widget.setLayout(info_box)
        info_widget.setMinimumWidth(340)
        info_widget.setMaximumWidth(400)
        detail_layout.addWidget(info_widget)

        # Middle altitude plot panel
        self.canvas = AltitudeCanvas(detail_card)
        detail_layout.addWidget(self.canvas, stretch=1)

        # Right polar sky map panel (3h after sunset)
        self.exo_skymap = SkyMapCanvas(detail_card)
        self.exo_skymap.setMinimumWidth(260)
        self.exo_skymap.setMaximumWidth(320)
        self.exo_skymap.right_clicked.connect(self._open_exo_large_map)
        detail_layout.addWidget(self.exo_skymap)

        splitter.addWidget(detail_card)
        splitter.setSizes([430, 270])
        tab_exo_layout.addWidget(splitter)
        self.tabs.addTab(tab_exo, "Transiti Esopianeti")

        # ================= TAB 2: VARIABILI RAPIDE (TIPO DY PEG) =================
        tab_fv = QWidget()
        tab_fv_layout = QVBoxLayout(tab_fv)
        tab_fv_layout.setContentsMargins(6, 6, 6, 6)

        fv_splitter = QSplitter(Qt.Orientation.Vertical)

        self.fv_table = QTableWidget()
        self.fv_columns = [
            "Stella",
            "Tipo",
            "Periodo\n(ciclo)",
            "Ampiezza\n(ΔV mag)",
            "Mag V\n(min–max)",
            "Altezza\n(3h post-tramonto)",
            "RA (J2000)",
            "Dec (J2000)",
            "Nome\nSeestar",
            "Note",
        ]
        self.fv_table.setColumnCount(len(self.fv_columns))
        self.fv_table.setHorizontalHeaderLabels(self.fv_columns)
        self.fv_table.setAlternatingRowColors(True)
        self.fv_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.fv_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.fv_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.fv_table.setSortingEnabled(True)
        self.fv_table.verticalHeader().setVisible(False)
        self.fv_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.fv_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.fv_table.itemSelectionChanged.connect(self._on_fv_selected)
        self.fv_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.fv_table.customContextMenuRequested.connect(self._on_fv_table_right_click)
        fv_splitter.addWidget(self.fv_table)

        fv_detail_card = QFrame()
        fv_detail_card.setObjectName("card")
        fv_detail_layout = QHBoxLayout(fv_detail_card)
        fv_detail_layout.setContentsMargins(12, 10, 12, 10)
        fv_detail_layout.setSpacing(14)

        fv_info_box = QVBoxLayout()
        self.lbl_fv_title = QLabel("Variabile Rapida — Mappa 3 ore dopo il tramonto")
        self.lbl_fv_title.setObjectName("sectionTitle")
        fv_info_box.addWidget(self.lbl_fv_title)

        self.lbl_fv_body = QLabel(
            "Seleziona una stella variabile rapida (tipo DY Pegasi / HADS / SX Phe) per vedere\n"
            "dove si trova nel cielo (N-S-E-O con Zenit al centro) nelle 3 ore dopo il tramonto."
        )
        self.lbl_fv_body.setWordWrap(True)
        self.lbl_fv_body.setStyleSheet("color: #cbd5e1; line-height: 1.4;")
        fv_info_box.addWidget(self.lbl_fv_body)

        fv_btn_row = QHBoxLayout()
        self.btn_fv_copy = QPushButton("Copia RA / Dec (J2000)")
        self.btn_fv_copy.setEnabled(False)
        self.btn_fv_copy.clicked.connect(self._copy_fv_radec)
        fv_btn_row.addWidget(self.btn_fv_copy)
        fv_btn_row.addStretch()
        fv_info_box.addLayout(fv_btn_row)
        fv_info_box.addStretch()

        fv_info_widget = QWidget()
        fv_info_widget.setLayout(fv_info_box)
        fv_detail_layout.addWidget(fv_info_widget, stretch=1)

        self.fv_skymap = SkyMapCanvas(fv_detail_card)
        self.fv_skymap.setMinimumWidth(300)
        self.fv_skymap.setMaximumWidth(360)
        self.fv_skymap.right_clicked.connect(self._open_fv_large_map)
        fv_detail_layout.addWidget(self.fv_skymap)

        fv_splitter.addWidget(fv_detail_card)
        fv_splitter.setSizes([410, 290])
        tab_fv_layout.addWidget(fv_splitter)
        self.tabs.addTab(tab_fv, "Variabili Rapide (tipo DY Peg)")

        # Status bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Avvio in corso...")

    def _set_tonight(self):
        now = datetime.now()
        d = now - timedelta(days=1) if now.hour < 6 else now
        self.date_edit.setDate(QDate(d.year, d.month, d.day))
        self._recalculate()

    def _load_catalog_async(self, force_refresh: bool = False):
        self.btn_refresh.setEnabled(False)
        self.btn_calc.setEnabled(False)
        self.status_bar.showMessage(
            "Download catalogo aggiornato da ExoClock..." if force_refresh else "Caricamento catalogo ExoClock..."
        )
        self.loader = CatalogLoaderThread(force_refresh=force_refresh)
        self.loader.finished.connect(self._on_catalog_loaded)
        self.loader.error.connect(self._on_catalog_error)
        self.loader.start()

    def _on_catalog_loaded(self, data: dict, downloaded: bool):
        self.catalog = data
        self.btn_refresh.setEnabled(True)
        self.btn_calc.setEnabled(True)
        src = "scaricato da ExoClock" if downloaded else "caricato da cache locale"
        self.status_bar.showMessage(f"Catalogo pronto: {len(data)} esopianeti ({src}).")
        self._recalculate()

    def _on_catalog_error(self, err: str):
        self.btn_refresh.setEnabled(True)
        self.btn_calc.setEnabled(True)
        self.status_bar.showMessage(f"Errore caricamento catalogo: {err}")
        QMessageBox.warning(self, "Errore ExoClock", f"Impossibile caricare il catalogo ExoClock:\n{err}")

    def _recalculate(self):
        if not self.catalog:
            return
        qd = self.date_edit.date()
        date_local = datetime(qd.year(), qd.month(), qd.day())
        lat = self.spin_lat.value()
        lon = self.spin_lon.value()
        min_depth = self.spin_depth.value()
        max_mag = self.spin_mag.value()
        min_alt = self.spin_alt.value()
        only_complete = self.chk_complete.isChecked()

        self.current_results, self.win_start, self.win_end = compute_transits(
            self.catalog,
            date_local=date_local,
            lat_deg=lat,
            lon_deg=lon,
            min_depth_mmag=min_depth,
            max_mag=max_mag,
            min_alt_deg=min_alt,
            only_complete=only_complete,
        )
        self.fast_var_results, self.fv_sunset, self.fv_t_start, _ = compute_fast_variables(
            date_local=date_local,
            lat_deg=lat,
            lon_deg=lon,
            min_alt_deg=min_alt,
        )
        self._populate_table()
        self._populate_fv_table()
        self.status_bar.showMessage(
            f"Trovati {len(self.current_results)} transiti e {len(self.fast_var_results)} variabili rapide | "
            f"Tramonto: {self.fv_sunset.strftime('%H:%M')} • Finestra notturna: {self.win_start.strftime('%H:%M')} → {self.win_end.strftime('%H:%M')} (ora locale)"
        )

    def _populate_table(self):
        query = self.txt_search.text().strip().lower()
        filtered = [r for r in self.current_results if query in r["name"].lower()]

        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(filtered))

        for row_idx, r in enumerate(filtered):
            name_item = QTableWidgetItem(r["name"])
            name_item.setData(Qt.ItemDataRole.UserRole, r)
            name_font = QFont()
            name_font.setBold(True)
            name_item.setFont(name_font)
            name_item.setForeground(QColor("#38bdf8"))
            self.table.setItem(row_idx, 0, name_item)

            depth_str = f"{r['depth_mmag']:.1f} ({r['depth_pct']:.2f}%)"
            depth_item = NumericTableItem(depth_str, r["depth_mmag"])
            if r["depth_mmag"] >= 20.0:
                depth_item.setForeground(QColor("#4ade80"))
            elif r["depth_mmag"] >= 14.0:
                depth_item.setForeground(QColor("#a3e635"))
            self.table.setItem(row_idx, 1, depth_item)

            mag_str = f"{r['mag']:.2f}" if r["mag"] < 90 else "—"
            self.table.setItem(row_idx, 2, NumericTableItem(mag_str, r["mag"]))

            self.table.setItem(row_idx, 3, NumericTableItem(r["t_ing_dt"].strftime("%H:%M"), r["t_ing_jd"]))
            self.table.setItem(row_idx, 4, NumericTableItem(r["t_mid_dt"].strftime("%H:%M"), r["t_mid_jd"]))
            self.table.setItem(row_idx, 5, NumericTableItem(r["t_egr_dt"].strftime("%H:%M"), r["t_egr_jd"]))

            self.table.setItem(row_idx, 6, NumericTableItem(r["dur_str"], r["dur_h"]))
            self.table.setItem(row_idx, 7, NumericTableItem(f"{r['period_days']:.4f} gg", r["period_days"]))

            alt_str = f"{r['alt_ing']:.0f}° / {r['alt_mid']:.0f}° / {r['alt_egr']:.0f}°"
            self.table.setItem(row_idx, 8, NumericTableItem(alt_str, r["alt_mid"]))

            ra_item = QTableWidgetItem(r["ra_j2000"][:11])
            ra_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row_idx, 9, ra_item)

            dec_item = QTableWidgetItem(r["dec_j2000"][:11])
            dec_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row_idx, 10, dec_item)

            seestar_name = f"{r['ra_deg']:.3f}_{r['dec_deg']:.3f}"
            ss_item = QTableWidgetItem(seestar_name)
            ss_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            ss_item.setForeground(QColor("#f59e0b"))
            self.table.setItem(row_idx, 11, ss_item)

        self.table.setSortingEnabled(True)
        if filtered:
            self.table.selectRow(0)
        else:
            self.canvas._style_empty()
            self.btn_copy_radec.setEnabled(False)

    def _get_selected_transit(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        row = rows[0].row()
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_row_selected(self):
        r = self._get_selected_transit()
        if not r:
            return
        per_hours = r["period_days"] * 24.0
        self.lbl_det_title.setText(f"{r['name']}  •  Profondità {r['depth_mmag']:.1f} mmag ({r['depth_pct']:.2f}%)")
        self.lbl_det_body.setText(
            f"<b>Magnitudine stella (V/G):</b> {r['mag']:.2f}<br>"
            f"<b>Orario locale (Ing / Metà / Usc):</b> "
            f"{r['t_ing_dt'].strftime('%H:%M')} / {r['t_mid_dt'].strftime('%H:%M')} / {r['t_egr_dt'].strftime('%H:%M')}<br>"
            f"<b>Durata del transito:</b> {r['dur_str']} ({r['dur_h']:.2f} ore)<br>"
            f"<b>Periodo orbitale (ogni quanto transita):</b> {r['period_days']:.5f} giorni ({per_hours:.2f} ore)<br>"
            f"<b>Altezza (Ing / Metà / Usc):</b> {r['alt_ing']:.1f}° / {r['alt_mid']:.1f}° / {r['alt_egr']:.1f}°<br>"
            f"<b>Coordinate J2000:</b> RA <code>{r['ra_j2000']}</code> | Dec <code>{r['dec_j2000']}</code><br>"
            f"<b>Nome probabile Seestar:</b> <code style='color:#f59e0b;'>{r['ra_deg']:.3f}_{r['dec_deg']:.3f}</code>"
        )
        self.btn_copy_radec.setEnabled(True)
        self.canvas.plot_transit(
            r,
            self.win_start,
            self.win_end,
            self.spin_lat.value(),
            self.spin_lon.value(),
            self.spin_alt.value(),
        )
        if self.fv_t_start is not None:
            self.exo_skymap.plot_track(
                r["name"],
                r["ra_deg"],
                r["dec_deg"],
                self.fv_t_start,
                3.0,
                self.spin_lat.value(),
                self.spin_lon.value(),
            )

    def _populate_fv_table(self):
        self.fv_table.setSortingEnabled(False)
        self.fv_table.setRowCount(len(self.fast_var_results))
        for row_idx, s in enumerate(self.fast_var_results):
            name_item = QTableWidgetItem(s["name"])
            name_item.setData(Qt.ItemDataRole.UserRole, s)
            font = QFont()
            font.setBold(True)
            name_item.setFont(font)
            name_item.setForeground(QColor("#38bdf8"))
            self.fv_table.setItem(row_idx, 0, name_item)

            type_item = QTableWidgetItem(s["type"])
            type_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.fv_table.setItem(row_idx, 1, type_item)

            self.fv_table.setItem(row_idx, 2, NumericTableItem(f"{s['dur_str']} ({s['period_h']:.2f}h)", s["period_h"]))

            amp_item = NumericTableItem(f"{s['amp']:.2f} mag", s["amp"])
            if s["amp"] >= 0.50:
                amp_item.setForeground(QColor("#4ade80"))
            self.fv_table.setItem(row_idx, 3, amp_item)

            self.fv_table.setItem(row_idx, 4, NumericTableItem(f"{s['mag_min']:.1f}–{s['mag_max']:.1f}", s["mag_min"]))

            alt_str = f"{s['alt_0']:.0f}° → {s['alt_3']:.0f}°"
            self.fv_table.setItem(row_idx, 5, NumericTableItem(alt_str, s["max_alt"]))

            ra_item = QTableWidgetItem(s["ra_j2000"])
            ra_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.fv_table.setItem(row_idx, 6, ra_item)

            dec_item = QTableWidgetItem(s["dec_j2000"])
            dec_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.fv_table.setItem(row_idx, 7, dec_item)

            seestar_name = f"{s['ra_deg']:.3f}_{s['dec_deg']:.3f}"
            ss_item = QTableWidgetItem(seestar_name)
            ss_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            ss_item.setForeground(QColor("#f59e0b"))
            self.fv_table.setItem(row_idx, 8, ss_item)

            note_item = QTableWidgetItem(s["notes"])
            self.fv_table.setItem(row_idx, 9, note_item)

        self.fv_table.setSortingEnabled(True)
        if self.fast_var_results:
            self.fv_table.selectRow(0)
        else:
            self.fv_skymap._style_empty()
            self.btn_fv_copy.setEnabled(False)

    def _get_selected_fv(self):
        rows = self.fv_table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.fv_table.item(rows[0].row(), 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_fv_selected(self):
        s = self._get_selected_fv()
        if not s:
            return
        t0_str = s["t_start"].strftime("%H:%M")
        t3_str = s["t_end"].strftime("%H:%M")
        self.lbl_fv_title.setText(f"{s['name']} ({s['type']})  •  Periodo {s['dur_str']}  •  ΔV = {s['amp']:.2f} mag")
        self.lbl_fv_body.setText(
            f"<b>Magnitudine V:</b> {s['mag_min']:.2f} – {s['mag_max']:.2f} (ampiezza {s['amp']:.2f} mag)<br>"
            f"<b>Periodo di oscillazione:</b> {s['dur_str']} ({s['period_h']:.3f} ore)<br>"
            f"<b>Finestra 3 ore post-tramonto:</b> {t0_str} → {t3_str} (tramonto alle {s['sunset'].strftime('%H:%M')})<br>"
            f"<b>Altezza ({t0_str} → {t3_str}):</b> {s['alt_0']:.0f}° → {s['alt_1']:.0f}° → {s['alt_2']:.0f}° → {s['alt_3']:.0f}°<br>"
            f"<b>Coordinate J2000:</b> RA <code>{s['ra_j2000']}</code> | Dec <code>{s['dec_j2000']}</code><br>"
            f"<b>Nome probabile Seestar:</b> <code style='color:#f59e0b;'>{s['ra_deg']:.3f}_{s['dec_deg']:.3f}</code><br>"
            f"<b>Note:</b> {s['notes']}<br><br>"
            f"<span style='color:#94a3b8;font-size:11px;'>Nella mappa a destra: <b>Verde</b> = inizio ({t0_str}), <b>Arancio</b> = fine ({t3_str}), <b>Z</b> = Zenit al centro.</span>"
        )
        self.btn_fv_copy.setEnabled(True)
        self.fv_skymap.plot_track(
            s["name"],
            s["ra_deg"],
            s["dec_deg"],
            s["t_start"],
            3.0,
            self.spin_lat.value(),
            self.spin_lon.value(),
        )

    def _copy_fv_radec(self):
        s = self._get_selected_fv()
        if not s:
            return
        text = f"{s['ra_j2000']} {s['dec_j2000']}"
        QApplication.clipboard().setText(text)
        self.status_bar.showMessage(f"Coordinate J2000 copiate negli appunti: {text}", 4000)

    def _on_exo_table_right_click(self, pos):
        item = self.table.itemAt(pos)
        if item is not None:
            self.table.selectRow(item.row())
            self._open_exo_large_map()

    def _open_exo_large_map(self):
        r = self._get_selected_transit()
        if not r or self.fv_t_start is None:
            return
        dlg = SkyMapDialog(
            name=r["name"],
            ra_deg=r["ra_deg"],
            dec_deg=r["dec_deg"],
            ra_str=r["ra_j2000"],
            dec_str=r["dec_j2000"],
            t_start=self.fv_t_start,
            hours=3.0,
            lat=self.spin_lat.value(),
            lon=self.spin_lon.value(),
            parent=self,
        )
        dlg.exec()

    def _on_fv_table_right_click(self, pos):
        item = self.fv_table.itemAt(pos)
        if item is not None:
            self.fv_table.selectRow(item.row())
            self._open_fv_large_map()

    def _open_fv_large_map(self):
        s = self._get_selected_fv()
        if not s:
            return
        dlg = SkyMapDialog(
            name=s["name"],
            ra_deg=s["ra_deg"],
            dec_deg=s["dec_deg"],
            ra_str=s["ra_j2000"],
            dec_str=s["dec_j2000"],
            t_start=s["t_start"],
            hours=3.0,
            lat=self.spin_lat.value(),
            lon=self.spin_lon.value(),
            parent=self,
        )
        dlg.exec()

    def _copy_selected_radec(self):
        r = self._get_selected_transit()
        if not r:
            return
        text = f"{r['ra_j2000']} {r['dec_j2000']}"
        QApplication.clipboard().setText(text)
        self.status_bar.showMessage(f"Coordinate J2000 copiate negli appunti: {text}", 4000)

    def _export_csv(self):
        if not self.current_results:
            QMessageBox.information(self, "Esporta CSV", "Nessun transito da esportare.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Esporta Transiti in CSV",
            f"transiti_{self.date_edit.date().toString('yyyy-MM-dd')}.csv",
            "CSV Files (*.csv)",
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(
                [
                    "Pianeta",
                    "Profondita_mmag",
                    "Profondita_pct",
                    "Mag_VG",
                    "Ingresso_Locale",
                    "Meta_Locale",
                    "Uscita_Locale",
                    "Durata",
                    "Periodo_giorni",
                    "Alt_Ing",
                    "Alt_Meta",
                    "Alt_Usc",
                    "RA_J2000",
                    "Dec_J2000",
                    "Nome_Seestar",
                ]
            )
            for r in self.current_results:
                writer.writerow(
                    [
                        r["name"],
                        f"{r['depth_mmag']:.2f}",
                        f"{r['depth_pct']:.2f}",
                        f"{r['mag']:.2f}",
                        r["t_ing_dt"].strftime("%Y-%m-%d %H:%M"),
                        r["t_mid_dt"].strftime("%Y-%m-%d %H:%M"),
                        r["t_egr_dt"].strftime("%Y-%m-%d %H:%M"),
                        r["dur_str"],
                        f"{r['period_days']:.5f}",
                        f"{r['alt_ing']:.1f}",
                        f"{r['alt_mid']:.1f}",
                        f"{r['alt_egr']:.1f}",
                        r["ra_j2000"],
                        r["dec_j2000"],
                        f"{r['ra_deg']:.3f}_{r['dec_deg']:.3f}",
                    ]
                )
        self.status_bar.showMessage(f"Esportato con successo: {path}", 5000)


def main():
    app = QApplication(sys.argv)
    window = RDMExoPlanetExplorer()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
