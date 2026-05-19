import json
import requests
from typing import List, Dict, Any, Optional

OLLAMA_BASE_URL = "http://localhost:11434"

class OllamaClient:
    def __init__(self, base_url: str = OLLAMA_BASE_URL):
        self.base_url = base_url

    def get_local_models(self) -> List[str]:
        """Fetch list of local model names from Ollama."""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            if response.status_code == 200:
                data = response.json()
                models = [model["name"] for model in data.get("models", [])]
                return models
            return []
        except Exception as e:
            print(f"Error fetching Ollama models: {e}")
            return []

    def generate_distro_plan(self, prompt: str, model: str) -> Dict[str, Any]:
        """Query Ollama to generate a structured JSON distro plan based on the user prompt."""
        system_prompt = (
            "You are an expert Linux architect. Your job is to convert the user's natural language request "
            "for a custom Linux distribution into a structured JSON configuration that can be used to bootstrap "
            "and customize a Debian or Ubuntu system via debootstrap and chroot.\n\n"
            "The JSON must strictly conform to this schema:\n"
            "{\n"
            '  "distro_type": "ubuntu" | "debian",\n'
            '  "release": "noble" | "bookworm" | "jammy" | "bullseye",\n'
            '  "mirror_url": "string",\n'
            '  "display_name": "string",\n'
            '  "packages": ["string"],\n'
            '  "files": [\n'
            '    {\n'
            '      "path": "string",\n'
            '      "content": "string"\n'
            '    }\n'
            '  ],\n'
            '  "custom_commands": ["string"],\n'
            '  "default_user": {\n'
            '    "username": "string",\n'
            '    "shell": "string"\n'
            "  }\n"
            "}\n\n"
            "Guidelines:\n"
            "1. Choose the release and mirror matching the distro type. Use 'noble' for Ubuntu 24.04 with "
            "'http://archive.ubuntu.com/ubuntu/' or 'bookworm' for Debian 12 with 'http://deb.debian.org/debian/'.\n"
            "2. Under 'packages', list standard apt packages needed (e.g., 'curl', 'git', 'zsh', 'htop', 'build-essential', 'python3'). Do NOT include desktop environments unless explicitly requested.\n"
            "3. Under 'files', you can define config files, custom message-of-the-day (motd) files like '/etc/motd', etc.\n"
            "4. Under 'custom_commands', specify necessary commands to configure the packages, e.g. cloning shell plugins, setting aliases, downloading configs. Commands will run inside chroot.\n"
            "5. Under 'default_user', specify a standard non-root username (all lowercase, no spaces) and their default shell.\n"
            "6. Make sure to generate realistic package lists and commands. Only output the JSON object, nothing else."
        )

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Create a custom distribution configuration for: {prompt}"}
            ],
            "options": {
                "temperature": 0.2
            },
            "format": "json",
            "stream": False
        }

        try:
            response = requests.post(f"{self.base_url}/api/chat", json=payload, timeout=120)
            if response.status_code == 200:
                result_json = response.json()
                content = result_json.get("message", {}).get("content", "").strip()
                parsed_plan = json.loads(content)
                
                # Apply defaults and validations
                parsed_plan = self._validate_and_sanitize_plan(parsed_plan)
                return parsed_plan
            else:
                raise Exception(f"Ollama returned status code {response.status_code}: {response.text}")
        except Exception as e:
            print(f"Error calling Ollama API: {e}")
            # Return a fallback plan if the LLM call fails
            return self._get_fallback_plan(prompt)

    def _validate_and_sanitize_plan(self, plan: Dict[str, Any]) -> Dict[str, Any]:
        """Ensure the generated plan has all required fields and correct mirror URLs."""
        distro_type = plan.get("distro_type", "ubuntu").lower()
        if distro_type not in ["ubuntu", "debian"]:
            distro_type = "ubuntu"
        plan["distro_type"] = distro_type

        # Handle release and mirror mapping
        if distro_type == "ubuntu":
            if plan.get("release") not in ["noble", "jammy"]:
                plan["release"] = "noble"
            plan["mirror_url"] = "http://archive.ubuntu.com/ubuntu/"
        else:
            if plan.get("release") not in ["bookworm", "bullseye"]:
                plan["release"] = "bookworm"
            plan["mirror_url"] = "http://deb.debian.org/debian/"

        # Ensure display name
        if not plan.get("display_name"):
            plan["display_name"] = "Custom AI Linux"

        # Ensure fields are lists
        if not isinstance(plan.get("packages"), list):
            plan["packages"] = ["curl", "git", "vim"]
        if not isinstance(plan.get("files"), list):
            plan["files"] = []
        if not isinstance(plan.get("custom_commands"), list):
            plan["custom_commands"] = []

        # Ensure default user
        default_user = plan.get("default_user", {})
        if not isinstance(default_user, dict):
            default_user = {}
        
        username = default_user.get("username", "developer").lower().replace(" ", "")
        if not username:
            username = "developer"
        shell = default_user.get("shell", "/bin/bash")
        if shell not in ["/bin/bash", "/bin/zsh", "/bin/sh"]:
            shell = "/bin/bash"

        plan["default_user"] = {
            "username": username,
            "shell": shell
        }
        
        return plan

    def _get_fallback_plan(self, prompt: str) -> Dict[str, Any]:
        """Provide a fallback plan if Ollama fails or is offline."""
        return {
            "distro_type": "ubuntu",
            "release": "noble",
            "mirror_url": "http://archive.ubuntu.com/ubuntu/",
            "display_name": "Fallback AI Linux",
            "packages": ["curl", "git", "vim", "htop", "tmux"],
            "files": [
                {
                    "path": "/etc/motd",
                    "content": "========================================\nWelcome to Fallback AI Linux!\nOllama service call failed, this is a fallback image.\n========================================"
                }
            ],
            "custom_commands": [
                "echo 'Running fallback customization...'"
            ],
            "default_user": {
                "username": "developer",
                "shell": "/bin/bash"
            }
        }
