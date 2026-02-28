# Blode Presser – Android app with Python logic

Android app built with **Kivy** (Python). All UI and logic are in Python; you build an APK with **Buildozer** on Linux or in WSL/macOS.

## Run on Windows (test without Android)

```Power-Shell
Set-ExecutionPolicy Unrestricted -Scope Process
cd c:\Users\Alex\Documents\blode_presser
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Build APK for Android

Buildozer runs on **Linux** (or **WSL2** on Windows). It needs Android SDK/NDK and will download them when you run it.

### 1. Use Linux or WSL2

On Windows, install [WSL2](https://docs.microsoft.com/en-us/windows/wsl/install) and open Ubuntu (or another distro).

### 2. Install buildozer and dependencies (Linux/WSL)

```bash
sudo apt update
sudo apt install -y python3-pip build-essential git zip unzip openjdk-17-jdk autoconf libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo5 cmake libffi-dev libssl-dev
pip install --user buildozer Cython
```

### 3. Copy project into WSL and build

```bash
# From WSL, e.g. copy from Windows:
cp -r /mnt/c/Users/Alex/Documents/blode_presser ~/blode_presser
cd ~/blode_presser
buildozer android debug
```

First run downloads SDK/NDK and can take 20–40 minutes. The APK will be in `bin/` (e.g. `bin/blodepresser-0.1-arm64-v8a-debug.apk`). Copy it to your phone and install.

## Project layout

- `main.py` – App entry point and Python logic (counter + Kivy UI).
- `buildozer.spec` – Buildozer config (app name, requirements, Android options).
- `requirements.txt` – For running on PC with `pip`.

## Extending the app

- Put more logic in `main.py` or in separate `.py` modules and import them.
- Add Kivy widgets and screens in Python, or use `.kv` files for UI.
- Add dependencies in `buildozer.spec` under `requirements = ...` and in `requirements.txt` for PC.

## Alternative: Flet

For a Flutter-based option (also Python UI → Android), see [Flet](https://flet.dev/). Kivy + Buildozer is used here so the whole app stays in Python and builds with one tool.
