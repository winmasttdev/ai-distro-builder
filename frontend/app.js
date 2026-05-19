document.addEventListener("DOMContentLoaded", () => {
    // DOM Elements
    const promptInput = document.getElementById("prompt");
    const modelSelect = document.getElementById("model");
    const btnPlan = document.getElementById("btn-plan");
    const planSection = document.getElementById("plan-section");
    const blueprintName = document.getElementById("blueprint-name");
    
    // Preview fields
    const previewPackages = document.getElementById("preview-packages");
    const previewCommands = document.getElementById("preview-commands");
    const previewFiles = document.getElementById("preview-files");
    
    // Tab controls
    const tabButtons = document.querySelectorAll(".tab-btn");
    const tabPanes = document.querySelectorAll(".tab-pane");
    
    // Build triggers
    const btnBuild = document.getElementById("btn-build");
    
    // Console elements
    const terminalBody = document.getElementById("terminal-body");
    const terminalStatus = document.getElementById("terminal-status");
    
    // Deployment elements
    const deploymentSection = document.getElementById("deployment-section");
    const distroNameInput = document.getElementById("distro-name");
    const btnImport = document.getElementById("btn-import");
    
    // Distro listing elements
    const distrosList = document.getElementById("distros-list");
    
    // Notification elements
    const notification = document.getElementById("notification");
    const notificationMsg = document.getElementById("notification-msg");

    let currentPlan = null;
    let activeBuildId = null;

    // Initialize App
    fetchModels();
    fetchDistros();

    // 1. Fetch available Ollama models
    async function fetchModels() {
        try {
            const response = await fetch("/api/models");
            const data = await response.json();
            
            modelSelect.innerHTML = "";
            if (data.models && data.models.length > 0) {
                data.models.forEach(model => {
                    const option = document.createElement("option");
                    option.value = model;
                    option.textContent = model;
                    modelSelect.appendChild(option);
                });
            } else {
                modelSelect.innerHTML = `<option value="">No local models found</option>`;
                showNotification("No local Ollama models found. Ensure Ollama is running.", "error");
            }
        } catch (error) {
            console.error("Error fetching models:", error);
            modelSelect.innerHTML = `<option value="">Error connecting to Ollama</option>`;
            showNotification("Failed to connect to backend/Ollama.", "error");
        }
    }

    // 2. Fetch and render registered WSL distros
    async function fetchDistros() {
        try {
            const response = await fetch("/api/distros");
            const data = await response.json();
            
            distrosList.innerHTML = "";
            if (data.distros && data.distros.length > 0) {
                data.distros.forEach(distro => {
                    const tr = document.createElement("tr");
                    
                    const stateClass = distro.state.toLowerCase() === "running" ? "state-running" : "state-stopped";
                    const isDefaultBadge = distro.is_default ? " <span class='badge' style='font-size:0.6rem; padding: 0.1rem 0.4rem;'>Default</span>" : "";

                    tr.innerHTML = `
                        <td><strong>${distro.name}</strong>${isDefaultBadge}</td>
                        <td><span class="state-badge ${stateClass}">${distro.state}</span></td>
                        <td>v${distro.version}</td>
                        <td>
                            <button class="btn-launch" data-name="${distro.name}">Launch</button>
                        </td>
                    `;
                    distrosList.appendChild(tr);
                });

                // Attach event listeners to launch buttons
                document.querySelectorAll(".btn-launch").forEach(btn => {
                    btn.addEventListener("click", (e) => {
                        const name = e.target.getAttribute("data-name");
                        launchDistro(name);
                    });
                });
            } else {
                distrosList.innerHTML = `<tr><td colspan="4" class="empty-msg">No custom WSL distros found.</td></tr>`;
            }
        } catch (error) {
            console.error("Error fetching distros:", error);
            distrosList.innerHTML = `<tr><td colspan="4" class="empty-msg" style="color:var(--color-red);">Error reading WSL configuration.</td></tr>`;
        }
    }

    // 3. Generate distro blueprint plan
    btnPlan.addEventListener("click", async () => {
        const prompt = promptInput.value.trim();
        const model = modelSelect.value;

        if (!prompt) {
            showNotification("Please describe your distribution requirements.", "error");
            return;
        }
        if (!model) {
            showNotification("Please select a local Ollama model.", "error");
            return;
        }

        // Toggle Loading State
        btnPlan.disabled = true;
        btnPlan.querySelector(".btn-text").textContent = "Planning OS...";
        btnPlan.querySelector(".spinner").classList.remove("hidden");
        planSection.classList.add("hidden");
        deploymentSection.classList.add("hidden");

        appendTerminalLine("system-msg", `\n> Querying model '${model}' to design OS blueprint...`);
        appendTerminalLine("system-msg", `> Prompt: "${prompt}"`);

        try {
            const response = await fetch("/api/generate-plan", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ prompt, model })
            });

            if (!response.ok) {
                const err = await response.json();
                throw new Error(err.detail || "API returned an error");
            }

            currentPlan = await response.json();
            renderPlan(currentPlan);
            showNotification("OS Blueprint successfully generated!", "success");
            appendTerminalLine("system-msg", `> Blueprint successfully compiled: '${currentPlan.display_name}'. Review settings before building.`);
        } catch (error) {
            console.error("Error generating plan:", error);
            showNotification(`Failed to generate blueprint: ${error.message}`, "error");
            appendTerminalLine("error-msg", `> Error compiling blueprint: ${error.message}`);
        } finally {
            btnPlan.disabled = false;
            btnPlan.querySelector(".btn-text").textContent = "Generate Plan";
            btnPlan.querySelector(".spinner").classList.add("hidden");
        }
    });

    // Render generated plan in tabs
    function renderPlan(plan) {
        blueprintName.textContent = `${plan.distro_type} ${plan.release}`;
        
        // Render packages
        previewPackages.innerHTML = "";
        plan.packages.forEach(pkg => {
            const span = document.createElement("span");
            span.className = "pkg-tag";
            span.textContent = pkg;
            previewPackages.appendChild(span);
        });

        // Render commands
        previewCommands.textContent = plan.custom_commands.join("\n") || "# No custom commands defined";

        // Render files
        previewFiles.innerHTML = "";
        if (plan.files && plan.files.length > 0) {
            plan.files.forEach(file => {
                const item = document.createElement("div");
                item.className = "file-item";
                item.innerHTML = `
                    <div class="file-path">${file.path}</div>
                    <pre><code class="file-content">${file.content}</code></pre>
                `;
                previewFiles.appendChild(item);
            });
        } else {
            previewFiles.innerHTML = `<div class="empty-msg">No custom configurations written.</div>`;
        }

        // Show Section
        planSection.classList.remove("hidden");
    }

    // 4. Tab switching logic
    tabButtons.forEach(button => {
        button.addEventListener("click", () => {
            tabButtons.forEach(btn => btn.classList.remove("active"));
            tabPanes.forEach(pane => pane.classList.remove("active"));

            button.classList.add("active");
            const tabId = `tab-${button.getAttribute("data-tab")}`;
            document.getElementById(tabId).classList.add("active");
        });
    });

    // 5. Execute Build Pipeline
    btnBuild.addEventListener("click", async () => {
        if (!currentPlan) return;

        btnBuild.disabled = true;
        btnPlan.disabled = true;
        deploymentSection.classList.add("hidden");
        terminalStatus.textContent = "BUILDING";
        terminalStatus.style.borderColor = "var(--color-purple)";
        terminalStatus.style.color = "var(--color-purple)";

        appendTerminalLine("system-msg", `\n> Initiating build pipeline inside WSL for '${currentPlan.display_name}'...`);

        try {
            const response = await fetch("/api/build", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ plan: currentPlan })
            });

            if (!response.ok) {
                const err = await response.json();
                throw new Error(err.detail || "Build request failed");
            }

            const data = await response.json();
            activeBuildId = data.build_id;
            
            // Connect to log stream
            streamLogs(activeBuildId);
        } catch (error) {
            console.error("Error triggering build:", error);
            showNotification(`Build execution failed: ${error.message}`, "error");
            appendTerminalLine("error-msg", `> Build Error: ${error.message}`);
            resetBuildControls();
        }
    });

    // Stream logs using Server-Sent Events (SSE)
    function streamLogs(buildId) {
        const eventSource = new EventSource(`/api/build/logs/${buildId}`);
        
        eventSource.addEventListener("log", (e) => {
            appendTerminalLine("normal", e.data);
        });

        eventSource.addEventListener("end", (e) => {
            const finalStatus = e.data;
            eventSource.close();
            
            if (finalStatus === "success") {
                terminalStatus.textContent = "SUCCESS";
                terminalStatus.style.borderColor = "var(--color-green)";
                terminalStatus.style.color = "var(--color-green)";
                appendTerminalLine("success-msg", `\n=== BUILD SUCCESSFUL ===\nOS Tarball compiled successfully.\nReady to import into WSL.`);
                showNotification("OS Build Successful!", "success");
                
                // Prefill distro import name
                const defaultImportName = currentPlan.display_name.toLowerCase().replace(/[^a-z0-9]/g, "-");
                distroNameInput.value = defaultImportName;
                deploymentSection.classList.remove("hidden");
            } else {
                terminalStatus.textContent = "FAILED";
                terminalStatus.style.borderColor = "var(--color-red)";
                terminalStatus.style.color = "var(--color-red)";
                appendTerminalLine("error-msg", `\n=== BUILD FAILED ===\nCheck logs above to locate the script failure.\nEnsure WSL has root privileges.`);
                showNotification("OS Build Failed.", "error");
            }
            resetBuildControls();
        });

        eventSource.onerror = (err) => {
            console.error("SSE stream error:", err);
            appendTerminalLine("error-msg", `> Connection lost to build logger stream.`);
            eventSource.close();
            resetBuildControls();
        };
    }

    function resetBuildControls() {
        btnBuild.disabled = false;
        btnPlan.disabled = false;
    }

    // 6. WSL Import Distro
    btnImport.addEventListener("click", async () => {
        const distroName = distroNameInput.value.trim();
        if (!distroName) {
            showNotification("Please specify a WSL distribution name.", "error");
            return;
        }
        if (!activeBuildId) {
            showNotification("No active build tarball to register.", "error");
            return;
        }

        btnImport.disabled = true;
        btnImport.querySelector(".btn-text").textContent = "Registering...";
        btnImport.querySelector(".spinner").classList.remove("hidden");

        appendTerminalLine("system-msg", `\n> Registering custom distribution '${distroName}' into WSL...`);

        try {
            const response = await fetch("/api/import", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ build_id: activeBuildId, distro_name: distroName })
            });

            if (!response.ok) {
                const err = await response.json();
                throw new Error(err.detail || "WSL import failed");
            }

            const resData = await response.json();
            showNotification(`Distribution '${distroName}' successfully imported!`, "success");
            appendTerminalLine("success-msg", `\n=== WSL IMPORT SUCCESSFUL ===\nDistro '${distroName}' is registered and ready to use.\nClick 'Launch' in the registry or run 'wsl -d ${distroName}' in terminal.`);
            
            // Refresh distros list
            fetchDistros();
        } catch (error) {
            console.error("Error importing distro:", error);
            showNotification(`Failed to register WSL: ${error.message}`, "error");
            appendTerminalLine("error-msg", `> Import Error: ${error.message}`);
        } finally {
            btnImport.disabled = false;
            btnImport.querySelector(".btn-text").textContent = "Import WSL";
            btnImport.querySelector(".spinner").classList.add("hidden");
        }
    });

    // 7. Launch Distro in new terminal
    async function launchDistro(name) {
        showNotification(`Launching WSL distribution '${name}'...`, "success");
        try {
            const response = await fetch("/api/launch", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ distro_name: name })
            });
            if (!response.ok) {
                const err = await response.json();
                throw new Error(err.detail || "Launch failed");
            }
        } catch (error) {
            console.error("Error launching distro:", error);
            showNotification(`Launch error: ${error.message}`, "error");
        }
    }

    // Helper: Append console lines
    function appendTerminalLine(type, text) {
        const line = document.createElement("div");
        line.className = "terminal-line";
        if (type === "system-msg") line.classList.add("system-msg");
        if (type === "error-msg") line.classList.add("error-msg");
        if (type === "success-msg") line.classList.add("success-msg");
        
        line.textContent = text;
        terminalBody.appendChild(line);
        terminalBody.scrollTop = terminalBody.scrollHeight;
    }

    // Helper: Show custom notification toast
    function showNotification(msg, type = "success") {
        notificationMsg.textContent = msg;
        notification.classList.remove("hidden");
        
        if (type === "error") {
            notification.style.borderColor = "var(--color-red)";
            notification.style.boxShadow = "0 0 15px hsla(355, 85%, 55%, 0.35)";
        } else {
            notification.style.borderColor = "var(--color-cyan)";
            notification.style.boxShadow = "var(--neon-glow-cyan)";
        }

        setTimeout(() => {
            notification.classList.add("hidden");
        }, 4000);
    }
});
