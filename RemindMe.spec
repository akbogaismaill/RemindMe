# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import collect_all

datas = [('assets', 'assets'), ('locales', 'locales'), ('data', 'data')]
binaries = []
hiddenimports = []
hiddenimports += collect_submodules('remindme')
tmp_ret = collect_all('winrt')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Large libraries that are installed in this Python but never used by RemindMe; without this list PyInstaller
    # follows optional imports and packs ~1.7 GB of machine-learning and data-science code into the app.
    excludes=['tensorflow', 'tensorboard', 'keras', 'torch', 'torchvision', 'torchaudio', 'jax', 'jaxlib',
              'scipy', 'pandas', 'matplotlib', 'sklearn', 'skimage', 'sympy', 'numba', 'llvmlite', 'pyarrow',
              'h5py', 'grpc', 'transformers', 'onnxruntime', 'IPython', 'jupyter', 'notebook', 'ipykernel',
              'tkinter', 'PyQt5', 'PyQt6', 'pytest', 'setuptools', 'pip'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='RemindMe',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/app-icon.ico'],
    contents_directory='.',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='RemindMe',
)
