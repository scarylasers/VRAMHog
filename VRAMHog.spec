# PyInstaller spec for the one-file VRAMHog.exe.
#
# Build with:  python -m PyInstaller VRAMHog.spec --noconfirm
# or just run: powershell -ExecutionPolicy Bypass -File build_exe.ps1
#
# Only QtCore/QtGui/QtWidgets/QtNetwork are used. PySide6's PyInstaller hook
# otherwise pulls in WebEngine, Quick, 3D, Multimedia and friends, which roughly
# triples the download for no benefit -- hence the explicit exclude list.

EXCLUDED_QT = [
    "PySide6.Qt3DAnimation", "PySide6.Qt3DCore", "PySide6.Qt3DExtras",
    "PySide6.Qt3DInput", "PySide6.Qt3DLogic", "PySide6.Qt3DRender",
    "PySide6.QtBluetooth", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets", "PySide6.QtNfc", "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtPositioning", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.QtQuick3D", "PySide6.QtQuickControls2", "PySide6.QtQuickWidgets",
    "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtSensors",
    "PySide6.QtSerialPort", "PySide6.QtSpatialAudio", "PySide6.QtSql",
    "PySide6.QtStateMachine", "PySide6.QtSvg", "PySide6.QtSvgWidgets",
    "PySide6.QtTest", "PySide6.QtTextToSpeech", "PySide6.QtUiTools",
    "PySide6.QtWebChannel", "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick", "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebSockets", "PySide6.QtXml",
]

a = Analysis(
    # launcher.py, not vramhog/main.py -- see the docstring in launcher.py.
    ["launcher.py"],
    pathex=[],
    binaries=[],
    # The icon is read at runtime from sys._MEIPASS via widget.resource_path().
    datas=[("assets/vramhog.ico", "assets")],
    hiddenimports=["win32com.client"],  # reached only inside autostart._create_shortcut
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDED_QT + ["tkinter", "PIL", "numpy", "pytest", "matplotlib"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="VRAMHog",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,  # no console window; this is a desktop widget
    icon="assets/vramhog.ico",
    version="version_info.txt",
)
