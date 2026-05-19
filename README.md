# ForgeOS: Automatic AI Distro Builder

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-000000?logo=ollama&logoColor=white)](https://ollama.com)
[![WSL2](https://img.shields.io/badge/WSL2-Windows-0078D4?logo=windows&logoColor=white)](https://learn.microsoft.com/en-us/windows/wsl/)
[![Debian](https://img.shields.io/badge/Debian-Bookworm-A81D33?logo=debian&logoColor=white)](https://debian.org)
[![Ubuntu](https://img.shields.io/badge/Ubuntu-Noble-E95420?logo=ubuntu&logoColor=white)](https://ubuntu.com)
[![License](https://img.shields.io/badge/License-MIT-green?logo=opensourceinitiative&logoColor=white)](LICENSE)
[![Made with AI](https://img.shields.io/badge/Made%20with-AI%20%F0%9F%A4%96-blueviolet)]()

ForgeOS is a premium, modern tool that leverages local LLM models (via **Ollama**) to design, bootstrap, and configure custom Linux distributions (Debian and Ubuntu) and register them directly into **Windows Subsystem for Linux (WSL)** with a single click.

With ForgeOS, you can simply type what kind of Linux distribution you want (e.g., *"A lightweight developer environment for Python and Rust with Neovim, tmux, and Zsh"*), review the AI-designed blueprint (packages, configurations, setup commands), and watch in real-time as it bootstraps, builds, and imports your custom OS.

---

## 📸 Architecture & Workflow

```mermaid
graph TD
    A[Web Frontend UI] -->|1. Prompt & Model| B[FastAPI Backend]
    B -->|2. Structured Chat API| C[Local Ollama]
    C -->|3. JSON OS Blueprint| B
    B -->|4. Render Blueprint| A
    A -->|5. Trigger Build| B
    B -->|6. Generate Build Script| D[WSL Ubuntu Host]
    D -->|7. debootstrap & chroot| E[Custom RootFS]
    E -->|8. Compress tar.gz| B
    B -->|9. Stream Logs SSE| A
    A -->|10. Register Distro| B
    B -->|11. wsl --import| F[WSL Distro Registry]
    A -->|12. Click Launch| G[Spawn Terminal Console]
```

1. **AI Design**: The frontend queries local Ollama models (e.g., `qwen3-coder`, `llama3`, or `deepseek-r1`) to generate a clean, validated JSON config containing packages, custom configuration files, setup commands, and user credentials.
2. **WSL Bootstrap**: The backend generates a bash build script and runs it in the local WSL Ubuntu instance as `root`. The script utilizes `debootstrap --variant=minbase` to download and install a clean, minimal root filesystem.
3. **Chroot Customization**: The build script mounts `/dev`, `/proc`, and `/sys` bindings, writes configuration files (like custom MOTDs, aliases, and settings), chroots inside the filesystem to run `apt-get install`, creates the default user with passwordless sudo access, and executes AI-customized scripts.
4. **Export & Pack**: Once setup is completed, the directory is compressed into a WSL-ready `.tar.gz` and saved to the Windows host.
5. **Instant Deployment**: The user registers the distro with a name. The backend calls `wsl --import` to import the distro. The user can click **Launch** to instantly start a new terminal running their brand-new custom OS!

---

## ✨ Features

- **Local & Private**: Runs entirely on your local machine using local Ollama models and your existing WSL instance. No APIs, telemetry, or cloud dependencies.
- **Real-Time Terminal Logs**: Streams raw subprocess stdout/stderr output from the WSL bootstrap process using Server-Sent Events (SSE).
- **Glassmorphic neon UI**: Premium interface built with dark mode gradients, hover micro-animations, Outfit/JetBrains typography, and active state indicators.
- **Tabbed Blueprints**: Allows reviewing and editing packages, configuration file contents, and initialization shell commands before compiling.
- **One-click Import & Launch**: Directly imports compile targets as active WSL instances and boots them in individual console instances.

---

## 🛠️ Prerequisites

1. **Windows 10/11** with WSL2 enabled.
2. **WSL Ubuntu** installed and set up (this is used as the builder environment).
3. **Python 3.10+** installed on your Windows host.
4. **Ollama** running locally on Windows with one or more models installed (e.g. `llama3:latest`, `qwen3-coder:30b`, etc.).

---

## 🚀 Getting Started

1. **Clone/Download the repository** to your local Windows directory.
2. **Double-click `run.bat`** (or execute it in Command Prompt/PowerShell):
   ```cmd
   run.bat
   ```
   *This script will automatically:*
   - Create a Python virtual environment (`.venv`) inside the folder.
   - Install all Python backend dependencies.
   - Launch the FastAPI server on `http://localhost:8000`.
   - Open `http://localhost:8000` in your default web browser.

---

## 📝 Customization Example Prompt

> "Create a minimal Debian-based hacking distribution. Preinstall `nmap`, `hydra`, `curl`, and `git`. Add a custom message of the day (MOTD) that says 'Welcome to ShadowNet WSL Edition' and make the default shell zsh."

---

## ⚖️ License

Distributed under the MIT License. See `LICENSE` for details.
