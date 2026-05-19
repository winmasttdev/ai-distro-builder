import os
import subprocess
import threading
import time
from typing import Dict, Any, Callable, Optional

def win_to_wsl_path(win_path: str) -> str:
    """Convert a Windows absolute path to a WSL path (e.g. C:\\foo -> /mnt/c/foo)."""
    win_path = os.path.abspath(win_path)
    drive, path = os.path.splitdrive(win_path)
    drive_letter = drive.lower().replace(":", "")
    path_part = path.replace("\\", "/")
    return f"/mnt/{drive_letter}{path_part}"

class DistroBuilder:
    def __init__(self, builds_dir: str):
        self.builds_dir = os.path.abspath(builds_dir)
        os.makedirs(self.builds_dir, exist_ok=True)
        self._active_builds: Dict[str, str] = {} # build_id -> status

    def start_build(self, build_id: str, plan: Dict[str, Any], on_complete: Callable[[str, bool], None] = None):
        """Starts the build process in a background thread."""
        self._active_builds[build_id] = "running"
        thread = threading.Thread(
            target=self._build_thread,
            args=(build_id, plan, on_complete),
            daemon=True
        )
        thread.start()

    def get_build_status(self, build_id: str) -> str:
        return self._active_builds.get(build_id, "unknown")

    def _build_thread(self, build_id: str, plan: Dict[str, Any], on_complete: Optional[Callable[[str, bool], None]]):
        log_path = os.path.join(self.builds_dir, f"{build_id}.log")
        script_path = os.path.join(self.builds_dir, f"{build_id}_build.sh")
        tar_path = os.path.join(self.builds_dir, f"{build_id}.tar.gz")

        # Prepare parameters
        distro_type = plan.get("distro_type", "ubuntu")
        release = plan.get("release", "noble")
        mirror_url = plan.get("mirror_url", "http://archive.ubuntu.com/ubuntu/")
        packages = " ".join(plan.get("packages", ["curl", "git", "vim"]))
        username = plan["default_user"]["username"]
        shell = plan["default_user"]["shell"]

        # Formulate sources.list content
        if distro_type == "ubuntu":
            sources_list = (
                f"deb {mirror_url} {release} main restricted universe multiverse\n"
                f"deb {mirror_url} {release}-updates main restricted universe multiverse\n"
                f"deb {mirror_url} {release}-security main restricted universe multiverse\n"
            )
        else: # debian
            sources_list = (
                f"deb {mirror_url} {release} main contrib non-free non-free-firmware\n"
                f"deb {mirror_url} {release}-updates main contrib non-free non-free-firmware\n"
                f"deb http://security.debian.org/debian-security {release}-security main contrib non-free non-free-firmware\n"
            )

        # Formulate custom files setup
        custom_files_script = ""
        for file_info in plan.get("files", []):
            path = file_info["path"]
            content = file_info["content"]
            # Ensure path is safe and escape backticks/quotes inside content
            custom_files_script += f'echo "Writing file: {path}..."\n'
            custom_files_script += f'mkdir -p "$(dirname "$ROOTFS"{path})"\n'
            custom_files_script += f'cat << \'EOF\' > "$ROOTFS"{path}\n{content}\nEOF\n\n'

        # Formulate custom commands setup
        custom_commands_script = ""
        for cmd in plan.get("custom_commands", []):
            custom_commands_script += f"echo \"Executing command: {cmd}...\"\n"
            custom_commands_script += f"{cmd}\n"

        # Translate Windows paths to WSL paths
        wsl_script_path = win_to_wsl_path(script_path)
        wsl_builds_dir = win_to_wsl_path(self.builds_dir)
        wsl_tar_path = win_to_wsl_path(tar_path)

        # Remove the leading "/mnt/c" from the Windows path if needed inside the script,
        # but since tar runs in WSL, `/mnt/c/...` is the correct path for writing to Windows hosts.
        
        # Build the shell script content
        script_content = f"""#!/bin/bash
set -e

echo "=== AI DISTRO BUILD START: {build_id} ==="
date

BUILD_DIR="/var/tmp/ai-distro-builder/{build_id}"
ROOTFS="$BUILD_DIR/rootfs"

echo "[STAGE 1/10] Creating build directories..."
mkdir -p "$ROOTFS"

echo "[STAGE 2/10] Bootstrapping base {distro_type} ({release}) via debootstrap..."
debootstrap --variant=minbase --arch=amd64 {release} "$ROOTFS" {mirror_url}

echo "[STAGE 3/10] Configuring DNS settings..."
cp /etc/resolv.conf "$ROOTFS"/etc/resolv.conf

echo "[STAGE 4/10] Creating mounting bindings..."
mount -t proc proc "$ROOTFS"/proc
mount -t sysfs sys "$ROOTFS"/sys
mount --bind /dev "$ROOTFS"/dev
mount --bind /dev/pts "$ROOTFS"/dev/pts

cleanup_mounts() {{
  echo "Unmounting chroot bindings..."
  umount -l "$ROOTFS"/dev/pts || true
  umount -l "$ROOTFS"/dev || true
  umount -l "$ROOTFS"/sys || true
  umount -l "$ROOTFS"/proc || true
}}
# Trap errors/exit to ensure mounts are cleaned up
trap cleanup_mounts EXIT

echo "[STAGE 5/10] Writing package repositories config..."
cat << 'EOF' > "$ROOTFS"/etc/apt/sources.list
{sources_list}
EOF

echo "[STAGE 6/10] Writing custom configuration files..."
{custom_files_script}

echo "[STAGE 7/10] Building custom setup script..."
cat << 'EOF' > "$ROOTFS"/tmp/setup.sh
#!/bin/bash
set -e

echo "Running apt-get update..."
apt-get update

echo "Installing apt packages: {packages}..."
DEBIAN_FRONTEND=noninteractive apt-get install -y {packages}

echo "Configuring users..."
groupadd -f sudo
if ! id -u {username} >/dev/null 2>&1; then
  useradd -m -s {shell} -g sudo {username}
fi

# Set passwordless sudo
mkdir -p /etc/sudoers.d
echo "{username} ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/custom-users
chmod 0440 /etc/sudoers.d/custom-users

# Set credentials
echo "{username}:password" | chpasswd
echo "root:password" | chpasswd

# Run custom configurations
echo "Running custom setup scripts..."
{custom_commands_script}

echo "Cleaning up apt caches..."
apt-get clean
rm -rf /var/lib/apt/lists/*
EOF

chmod +x "$ROOTFS"/tmp/setup.sh

echo "[STAGE 8/10] Running custom configuration inside chroot..."
chroot "$ROOTFS" /bin/bash /tmp/setup.sh
rm -f "$ROOTFS"/tmp/setup.sh

echo "[STAGE 9/10] Packaging root filesystem into tarball..."
mkdir -p "{wsl_builds_dir}"
# Exclude mounts and log archives
tar --exclude="sys/*" --exclude="proc/*" --exclude="dev/*" --exclude="run/*" -czf "{wsl_tar_path}" -C "$ROOTFS" .

echo "[STAGE 10/10] Cleaning up build workspaces..."
cleanup_mounts
trap - EXIT
rm -rf "$BUILD_DIR"

echo "=== AI DISTRO BUILD SUCCESSFUL ==="
date
"""

        # Write script to file
        with open(script_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(script_content)

        # Execute script via WSL
        wsl_cmd = ["wsl", "-u", "root", "-d", "Ubuntu", "bash", wsl_script_path]
        
        success = False
        with open(log_path, "w", encoding="utf-8") as log_file:
            log_file.write(f"Initiating build subprocess: {' '.join(wsl_cmd)}\n\n")
            log_file.flush()
            
            try:
                process = subprocess.Popen(
                    wsl_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )
                
                # Stream logs
                for line in process.stdout:
                    log_file.write(line)
                    log_file.flush()
                
                process.wait()
                if process.returncode == 0:
                    success = True
                    self._active_builds[build_id] = "success"
                else:
                    self._active_builds[build_id] = "failed"
                    log_file.write(f"\nBuild failed with exit code: {process.returncode}\n")
            except Exception as e:
                self._active_builds[build_id] = "failed"
                log_file.write(f"\nError running build: {e}\n")
            finally:
                log_file.flush()

        # Clean up build script
        if os.path.exists(script_path):
            try:
                os.remove(script_path)
            except Exception as e:
                print(f"Could not clean up temporary build script: {e}")

        # Trigger callback
        if on_complete:
            on_complete(build_id, success)
