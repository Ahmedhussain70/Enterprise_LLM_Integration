(() => {
  const AUTH_TOKEN_KEY = "accounting_ai_auth_token";
  const authGate = document.getElementById("auth-gate");
  const authGateMsg = document.getElementById("auth-gate-msg");
  const adminContent = document.getElementById("admin-content");
  const userBadge = document.getElementById("admin-user-badge");
  const tokenForm = document.getElementById("token-form");
  const tokenInput = document.getElementById("admin-token-input");

  const { bindForm, showToast } = window.AdminFormUtils;

  let selectedSystemId = null;
  let selectedSystemKey = null;

  function getToken() {
    return (sessionStorage.getItem(AUTH_TOKEN_KEY) || "").trim();
  }

  async function apiFetch(path, options = {}) {
    const token = getToken();
    const headers = {
      ...(options.headers || {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    };
    const res = await fetch(path, { ...options, headers, credentials: "same-origin" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detailMsg = Array.isArray(data.detail)
        ? data.detail.map((d) => d.msg).join("; ")
        : data.detail;
      const err = new Error(detailMsg || `HTTP ${res.status}`);
      err.status = res.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  // Bind reusable validation schemas to all 6 dashboard forms
  const tokenValidator = bindForm(tokenForm, {
    token: { required: true, minLength: 10, label: "Admin Bearer JWT" },
  });

  const addSystemForm = document.getElementById("add-system-form");
  const systemValidator = bindForm(addSystemForm, {
    system_key: {
      required: true,
      minLength: 2,
      maxLength: 48,
      pattern: /^[a-z][a-z0-9_]*$/,
      patternMessage: "Use lowercase letters, numbers, and underscores starting with a letter.",
      label: "System Key",
    },
    name: { required: true, minLength: 2, maxLength: 120, label: "Display Name" },
    base_url: { required: true, url: true, maxLength: 500, label: "Base URL" },
    auth_scheme: { required: true, select: true, label: "Authentication Scheme" },
    auth_env_var: {
      maxLength: 80,
      pattern: /^[A-Z][A-Z0-9_]*$/,
      patternMessage: "Env var name must be UPPERCASE_WITH_UNDERSCORES.",
      label: "Environment Variable Name",
    },
    description: { maxLength: 500, label: "Description" },
  });

  const addEndpointForm = document.getElementById("add-endpoint-form");
  const endpointValidator = bindForm(addEndpointForm, {
    name: {
      required: true,
      minLength: 2,
      maxLength: 80,
      pattern: /^[a-z][a-z0-9_]*$/,
      patternMessage: "Use snake_case starting with a lowercase letter.",
      label: "Endpoint Name",
    },
    method: { required: true, select: true, label: "HTTP Method" },
    path: {
      required: true,
      minLength: 1,
      maxLength: 240,
      custom: (val) => {
        if (!val.startsWith("/")) return "API Path must start with '/'.";
        if (val.includes("..")) return "API Path must not contain '..'.";
        return "";
      },
      label: "API Path",
    },
    timeout_seconds: { required: true, number: true, min: 1, max: 120, label: "Timeout" },
    description: { maxLength: 500, label: "Description" },
  });

  const editSystemForm = document.getElementById("edit-system-form");
  const editSystemValidator = bindForm(editSystemForm, {
    system_key: {
      required: true,
      minLength: 2,
      maxLength: 48,
      pattern: /^[a-z][a-z0-9_]*$/,
      patternMessage: "Use snake_case starting with a lowercase letter.",
      label: "System Key",
    },
    name: { required: true, minLength: 2, maxLength: 120, label: "Display Name" },
    base_url: { required: true, url: true, maxLength: 500, label: "Base URL" },
    auth_scheme: { required: true, select: true, label: "Auth Scheme" },
    auth_env_var: {
      pattern: /^[A-Z][A-Z0-9_]*$/,
      patternMessage: "Env var name must be UPPERCASE_WITH_UNDERSCORES.",
      label: "Environment Variable Name",
    },
    description: { maxLength: 500, label: "Description" },
  });

  const PARAM_TYPES = ["string", "integer", "number", "boolean", "date", "datetime", "array", "object"];
  const PARAM_LOCATIONS = ["query", "path", "body"];

  function addParamRow(container, param = {}) {
    const row = document.createElement("div");
    row.className = "param-row";
    const rules = param.validation && typeof param.validation === "object" ? param.validation : {};
    const enumStr = Array.isArray(rules.enum) ? rules.enum.join(", ") : "";
    const typeOptions = PARAM_TYPES.map(
      (t) => `<option value="${t}" ${param.type === t ? "selected" : ""}>${t}</option>`
    ).join("");
    const locOptions = PARAM_LOCATIONS.map(
      (l) => `<option value="${l}" ${(param.location || "query") === l ? "selected" : ""}>${l}</option>`
    ).join("");
    row.innerHTML = `
      <div class="param-row-main">
        <input type="text" class="param-name" placeholder="param_name" value="${param.name || ""}" />
        <select class="param-type">${typeOptions}</select>
        <select class="param-location">${locOptions}</select>
        <label class="checkbox-row" style="white-space:nowrap;">
          <input type="checkbox" class="param-required" ${param.required ? "checked" : ""} />
          <span>Req</span>
        </label>
        <input type="text" class="param-default" placeholder="default" value="${param.default ?? ""}" />
        <input type="text" class="param-desc" placeholder="description" value="${param.description || ""}" />
        <button type="button" class="btn btn-danger btn-sm param-remove">✕</button>
      </div>
      <div class="param-row-rules">
        <input type="number" class="param-min" placeholder="min (optional)" value="${rules.min ?? ""}" />
        <input type="number" class="param-max" placeholder="max (optional)" value="${rules.max ?? ""}" />
        <input type="text" class="param-enum" placeholder="enum: a, b, c (optional)" value="${enumStr}" />
        <input type="text" class="param-pattern" placeholder="regex pattern (optional)" value="${rules.pattern || ""}" />
      </div>
    `;
    row.querySelector(".param-remove").onclick = () => row.remove();
    container.appendChild(row);
  }

  function collectParams(container) {
    const rows = Array.from(container.querySelectorAll(".param-row"));
    const out = [];
    for (const row of rows) {
      const name = row.querySelector(".param-name").value.trim();
      if (!name) continue;
      const defVal = row.querySelector(".param-default").value.trim();
      const validation = {};
      const minRaw = row.querySelector(".param-min").value.trim();
      const maxRaw = row.querySelector(".param-max").value.trim();
      const enumRaw = row.querySelector(".param-enum").value.trim();
      const patternRaw = row.querySelector(".param-pattern").value.trim();
      if (minRaw !== "") validation.min = Number(minRaw);
      if (maxRaw !== "") validation.max = Number(maxRaw);
      if (enumRaw !== "") {
        validation.enum = enumRaw.split(",").map((s) => s.trim()).filter(Boolean);
      }
      if (patternRaw !== "") validation.pattern = patternRaw;
      out.push({
        name,
        type: row.querySelector(".param-type").value,
        location: row.querySelector(".param-location").value,
        required: row.querySelector(".param-required").checked,
        default: defVal === "" ? null : defVal,
        description: row.querySelector(".param-desc").value.trim(),
        validation,
      });
    }
    return out;
  }

  function renderParamsList(container, rawParams) {
    container.innerHTML = "";
    let list = [];
    try {
      const parsed = typeof rawParams === "string" ? JSON.parse(rawParams || "[]") : rawParams;
      if (Array.isArray(parsed)) {
        list = parsed;
      } else if (parsed && typeof parsed === "object") {
        list = Object.entries(parsed).map(([name, hint]) => ({
          name,
          type: String(hint || "").toLowerCase().includes("int") ? "integer" : "string",
          location: "query",
          required: !String(hint || "").toLowerCase().includes("optional"),
          default: null,
          description: String(hint || ""),
        }));
      }
    } catch {
      list = [];
    }
    list.forEach((p) => addParamRow(container, p));
  }

  const addEpParamsList = document.getElementById("add-ep-params-list");
  const editEpParamsList = document.getElementById("edit-ep-params-list");
  document.getElementById("add-ep-add-param").onclick = () => addParamRow(addEpParamsList);
  document.getElementById("edit-ep-add-param").onclick = () => addParamRow(editEpParamsList);

  const editEndpointForm = document.getElementById("edit-endpoint-form");
  const editEndpointValidator = bindForm(editEndpointForm, {
    name: {
      required: true,
      minLength: 2,
      maxLength: 80,
      pattern: /^[a-z][a-z0-9_]*$/,
      patternMessage: "Use snake_case starting with a lowercase letter.",
      label: "Endpoint Name",
    },
    method: { required: true, select: true, label: "HTTP Method" },
    path: {
      required: true,
      minLength: 1,
      maxLength: 240,
      custom: (val) => {
        if (!val.startsWith("/")) return "API Path must start with '/'.";
        if (val.includes("..")) return "API Path must not contain '..'.";
        return "";
      },
      label: "API Path",
    },
    timeout_seconds: { required: true, number: true, min: 1, max: 120, label: "Timeout" },
    description: { maxLength: 500, label: "Description" },
  });

  const addSkillForm = document.getElementById("add-skill-form");
  const skillValidator = bindForm(addSkillForm, {
    skill_key: {
      required: true,
      minLength: 2,
      maxLength: 80,
      pattern: /^[a-z][a-z0-9_-]*$/,
      patternMessage: "Use lowercase letters, numbers, hyphens, or underscores.",
      label: "Skill Key",
    },
    name: { required: true, minLength: 2, maxLength: 120, label: "Skill Name" },
    description: { maxLength: 500, label: "Description" },
    instructions: { required: true, minLength: 5, maxLength: 10000, label: "Instructions" },
  });

  const addUserForm = document.getElementById("add-user-form");
  const userValidator = bindForm(addUserForm, {
    name: { required: true, minLength: 1, maxLength: 120, label: "Full Name" },
    email: { required: true, email: true, maxLength: 254, label: "Email Address" },
    password: { required: true, minLength: 6, maxLength: 256, label: "Password" },
    role: { required: true, select: true, label: "Role" },
  });

  const runtimeConfigForm = document.getElementById("runtime-config-form");
  const configValidator = bindForm(runtimeConfigForm, {
    ai_provider: { required: true, select: true, label: "AI Provider" },
    gemini_model: { required: true, minLength: 2, maxLength: 100, label: "Gemini Model" },
    claude_model: { required: true, minLength: 2, maxLength: 100, label: "Claude Model" },
    vector_top_k: { required: true, integer: true, min: 1, max: 50, label: "Vector Top-K" },
    cache_ttl_seconds: { required: true, integer: true, min: 0, max: 86400, label: "Cache TTL" },
    answer_cache_ttl_seconds: { required: true, integer: true, min: 0, max: 86400, label: "Answer Cache TTL" },
  });

  async function verifyAdminSession() {
    try {
      const user = await apiFetch("/api/v1/auth/me");
      if (user.role !== "admin") {
        authGateMsg.textContent = `Access denied for role '${user.role}'. Admin role required.`;
        authGate.hidden = false;
        adminContent.hidden = true;
        return false;
      }
      userBadge.textContent = `${user.username} (${user.role})`;
      authGate.hidden = true;
      adminContent.hidden = false;
      await loadSystems();
      return true;
    } catch (err) {
      if (err.status === 401) {
        sessionStorage.removeItem(AUTH_TOKEN_KEY);
        window.location.replace("/login?next=/admin");
        return false;
      }
      authGateMsg.textContent = err.message;
      authGate.hidden = false;
      adminContent.hidden = true;
      return false;
    }
  }

  document.getElementById("admin-logout-btn").addEventListener("click", async () => {
    try {
      await fetch("/api/v1/auth/logout", { method: "POST", credentials: "same-origin" });
    } catch (_err) {
      // ignore
    } finally {
      sessionStorage.removeItem(AUTH_TOKEN_KEY);
      window.location.replace("/login");
    }
  });

  tokenForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!tokenValidator.validate()) return;
    const tok = tokenInput.value.trim();
    tokenValidator.setSubmitting(true, "Authenticating...");
    try {
      sessionStorage.setItem(AUTH_TOKEN_KEY, tok);
      const ok = await verifyAdminSession();
      if (ok) {
        tokenInput.value = "";
        showToast("Authenticated as administrator.", "success");
      }
    } catch (err) {
      tokenValidator.applyBackendError(err);
    } finally {
      tokenValidator.setSubmitting(false);
    }
  });

  // Navigation
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const sec = btn.dataset.section;
      document.querySelectorAll(".admin-section").forEach((s) => {
        s.hidden = s.id !== `sec-${sec}`;
      });
      if (sec === "systems") await loadSystems();
      if (sec === "skills") await loadSkills();
      if (sec === "tools") await loadTools();
      if (sec === "users") await loadUsers();
      if (sec === "executions") await loadExecutions();
      if (sec === "config") await loadConfig();
      if (sec === "audit") await loadAudit();
    });
  });

  // Systems
  async function loadSystems() {
    const data = await apiFetch("/api/v1/admin/systems");
    const grid = document.getElementById("systems-list");
    grid.innerHTML = "";
    (data.items || []).forEach((sys) => {
      const card = document.createElement("div");
      card.className = "sys-card";
      card.innerHTML = `
        <h3>${sys.name}</h3>
        <p class="muted">Key: <code>${sys.system_key}</code> • ${sys.status}</p>
        <p class="muted">${sys.base_url}</p>
        <p class="muted">Endpoints: ${sys.enabled_endpoints}/${sys.registered_endpoints} • Tools: ${sys.associated_tools.length}</p>
      `;
      card.addEventListener("click", () => openSystemDetails(sys.id));
      grid.appendChild(card);
    });
  }

  async function openSystemDetails(systemId) {
    selectedSystemId = systemId;
    const data = await apiFetch(`/api/v1/admin/systems/${systemId}`);
    const sys = data.system;
    selectedSystemKey = sys.system_key;
    document.getElementById("system-details-panel").hidden = false;
    document.getElementById("detail-sys-title").textContent = `${sys.name} (${sys.system_key})`;
    const routerBadge = sys.router_registered ? "Registered" : "Not Registered";
    document.getElementById("detail-sys-meta").textContent = `${sys.base_url} • Auth: ${sys.auth_scheme} • Status: ${sys.status} • Router: ${routerBadge}`;
    editSystemForm.hidden = true;
    editEndpointForm.hidden = true;

    const editSysBtn = document.getElementById("btn-edit-system");
    editSysBtn.onclick = () => {
      editSystemValidator.clear();
      editEndpointForm.hidden = true;
      editSystemForm.elements.system_key.value = sys.system_key || "";
      editSystemForm.elements.system_key.disabled = Boolean(sys.is_builtin);
      editSystemForm.elements.name.value = sys.name || "";
      editSystemForm.elements.description.value = sys.description || "";
      editSystemForm.elements.base_url.value = sys.base_url || "";
      editSystemForm.elements.auth_scheme.value = sys.auth_scheme || "none";
      editSystemForm.elements.auth_env_var.value = sys.auth_env_var || "";
      editSystemForm.elements.sync_filesystem.checked = !sys.is_builtin;
      editSystemForm.elements.sync_filesystem.disabled = Boolean(sys.is_builtin);
      editSystemForm.hidden = false;
    };

    const genFilesBtn = document.getElementById("btn-generate-system-files");
    genFilesBtn.hidden = Boolean(sys.is_builtin);
    genFilesBtn.onclick = async () => {
      const out = document.getElementById("executor-output");
      out.hidden = false;
      out.textContent = "Generating project folders and endpoints...";
      genFilesBtn.disabled = true;
      const logs = [];
      try {
        try {
          const sysGen = await apiFetch(
            `/api/v1/admin/codegen/apply?action=add-system&system_key=${encodeURIComponent(sys.system_key)}`,
            { method: "POST" }
          );
          logs.push(sysGen.stdout);
        } catch (err) {
          logs.push(`System scaffold: ${err.message}`);
        }
        for (const ep of data.endpoints || []) {
          try {
            const epGen = await apiFetch(
              `/api/v1/admin/codegen/apply?action=add-endpoint&system_key=${encodeURIComponent(sys.system_key)}&endpoint_name=${encodeURIComponent(ep.name)}&path=${encodeURIComponent(ep.path)}&method=${encodeURIComponent(ep.method)}`,
              { method: "POST" }
            );
            logs.push(epGen.stdout);
          } catch (err) {
            logs.push(`Endpoint ${ep.name}: ${err.message}`);
          }
        }
        out.textContent = logs.filter(Boolean).join("\n\n") || "Project files generated.";
        showToast("Project files generation finished.", "success");
      } finally {
        genFilesBtn.disabled = false;
      }
    };

    const toggleBtn = document.getElementById("btn-toggle-system");
    toggleBtn.textContent = sys.is_enabled ? "Disable System" : "Enable System";
    toggleBtn.onclick = async () => {
      try {
        await apiFetch(`/api/v1/admin/systems/${systemId}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ is_enabled: !sys.is_enabled }),
        });
        showToast(`System ${sys.is_enabled ? "disabled" : "enabled"}.`, "success");
        await openSystemDetails(systemId);
        await loadSystems();
      } catch (err) {
        showToast(err.message, "error");
      }
    };

    document.getElementById("btn-delete-system").onclick = async () => {
      try {
        const preview = await apiFetch(`/api/v1/admin/systems/${systemId}/removal-preview`);
        const count = preview.dependencies.endpoints.length + preview.dependencies.tools.length + preview.dependencies.skills.length;
        const cliOut = preview.cli_preview?.stdout ? `\n\nCLI Dry-Run Preview:\n${preview.cli_preview.stdout}` : "";
        const out = document.getElementById("executor-output");
        if (cliOut) {
          out.hidden = false;
          out.textContent = preview.cli_preview.stdout;
        }
        if (!confirm(`Delete system '${sys.system_key}'?\nDependent DB items: ${count}.${cliOut}`)) return;
        await apiFetch(`/api/v1/admin/systems/${systemId}?confirm_cascade=true`, { method: "DELETE" });
        document.getElementById("system-details-panel").hidden = true;
        showToast(`System '${sys.system_key}' deleted.`, "success");
        await loadSystems();
      } catch (err) {
        showToast(err.message, "error");
      }
    };

    const tbody = document.getElementById("detail-endpoints-body");
    tbody.innerHTML = "";
    (data.endpoints || []).forEach((ep) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${ep.name}</td>
        <td><code>${ep.method}</code></td>
        <td><code>${ep.path}</code></td>
        <td>${ep.timeout_seconds}s</td>
        <td>${ep.is_enabled ? "Enabled" : "Disabled"}</td>
        <td class="row-actions">
          <button type="button" class="btn btn-outline btn-sm" data-act="edit">Edit</button>
          <button type="button" class="btn btn-outline btn-sm" data-act="test">Test</button>
          <button type="button" class="btn btn-outline btn-sm" data-act="toggle">${ep.is_enabled ? "Disable" : "Enable"}</button>
          <button type="button" class="btn btn-danger btn-sm" data-act="del">Delete</button>
        </td>
      `;
      tr.querySelector('[data-act="edit"]').onclick = () => {
        editEndpointValidator.clear();
        editSystemForm.hidden = true;
        editEndpointForm.elements.endpoint_id.value = ep.id;
        editEndpointForm.elements.name.value = ep.name || "";
        editEndpointForm.elements.method.value = ep.method || "GET";
        editEndpointForm.elements.path.value = ep.path || "";
        editEndpointForm.elements.timeout_seconds.value = ep.timeout_seconds || 30;
        editEndpointForm.elements.description.value = ep.description || "";
        editEndpointForm.elements.delete_permitted.checked = Boolean(ep.delete_permitted);
        editEndpointForm.elements.sync_filesystem.checked = !sys.is_builtin;
        editEndpointForm.elements.sync_filesystem.disabled = Boolean(sys.is_builtin);
        renderParamsList(editEpParamsList, ep.parameters_json || ep.parameters || []);
        editEndpointForm.hidden = false;
      };
      tr.querySelector('[data-act="test"]').onclick = async () => {
        const out = document.getElementById("executor-output");
        out.hidden = false;
        out.textContent = "Executing...";
        try {
          const res = await apiFetch("/api/v1/admin/executor/execute", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ endpoint_id: ep.id, params: {} }),
          });
          out.textContent = JSON.stringify(res, null, 2);
          showToast(`Endpoint '${ep.name}' executed successfully.`, "success");
        } catch (err) {
          out.textContent = `Error: ${err.message}`;
          showToast(err.message, "error");
        }
      };
      tr.querySelector('[data-act="toggle"]').onclick = async () => {
        try {
          await apiFetch(`/api/v1/admin/endpoints/${ep.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ is_enabled: !ep.is_enabled }),
          });
          showToast(`Endpoint '${ep.name}' updated.`, "success");
          await openSystemDetails(systemId);
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      tr.querySelector('[data-act="del"]').onclick = async () => {
        try {
          const deps = await apiFetch(`/api/v1/admin/endpoints/${ep.id}/dependencies`);
          const depMsg = `Tools: ${deps.dependencies.tools.length}, Skills: ${deps.dependencies.skills.length}`;
          if (!confirm(`Delete endpoint '${ep.name}'? Dependencies (${depMsg})`)) return;
          await apiFetch(`/api/v1/admin/endpoints/${ep.id}?confirm_cascade=true`, { method: "DELETE" });
          showToast(`Endpoint '${ep.name}' deleted.`, "success");
          await openSystemDetails(systemId);
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      tbody.appendChild(tr);
    });
  }

  document.getElementById("cancel-edit-system").onclick = () => {
    editSystemValidator.clear();
    editSystemForm.hidden = true;
  };
  editSystemForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!selectedSystemId || !editSystemValidator.validate()) return;
    const fd = new FormData(editSystemForm);
    const payload = {
      name: String(fd.get("name") || "").trim(),
      description: String(fd.get("description") || "").trim(),
      base_url: String(fd.get("base_url") || "").trim(),
      auth_scheme: fd.get("auth_scheme") || "none",
      auth_env_var: String(fd.get("auth_env_var") || "").trim(),
      sync_filesystem: Boolean(editSystemForm.elements.sync_filesystem.checked),
    };
    if (!editSystemForm.elements.system_key.disabled) {
      payload.system_key = String(fd.get("system_key") || "").trim();
    }
    editSystemValidator.setSubmitting(true, "Updating...");
    try {
      await apiFetch(`/api/v1/admin/systems/${selectedSystemId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      editSystemForm.hidden = true;
      showToast(`System '${payload.name}' updated.`, "success");
      await openSystemDetails(selectedSystemId);
      await loadSystems();
    } catch (err) {
      editSystemValidator.applyBackendError(err);
      showToast(err.message, "error");
    } finally {
      editSystemValidator.setSubmitting(false);
    }
  });

  document.getElementById("cancel-edit-endpoint").onclick = () => {
    editEndpointValidator.clear();
    editEndpointForm.hidden = true;
  };
  editEndpointForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!selectedSystemId || !editEndpointValidator.validate()) return;
    const epId = editEndpointForm.elements.endpoint_id.value;
    const fd = new FormData(editEndpointForm);
    const payload = {
      name: String(fd.get("name") || "").trim(),
      method: fd.get("method") || "GET",
      path: String(fd.get("path") || "").trim(),
      timeout_seconds: Number(fd.get("timeout_seconds") || 30),
      description: String(fd.get("description") || "").trim(),
      delete_permitted: Boolean(fd.get("delete_permitted")),
      sync_filesystem: Boolean(editEndpointForm.elements.sync_filesystem.checked),
      parameters: collectParams(editEpParamsList),
    };
    editEndpointValidator.setSubmitting(true, "Updating...");
    try {
      await apiFetch(`/api/v1/admin/endpoints/${epId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      editEndpointForm.hidden = true;
      showToast(`Endpoint '${payload.name}' updated.`, "success");
      await openSystemDetails(selectedSystemId);
    } catch (err) {
      editEndpointValidator.applyBackendError(err);
      showToast(err.message, "error");
    } finally {
      editEndpointValidator.setSubmitting(false);
    }
  });

  document.getElementById("toggle-add-system").onclick = () => {
    systemValidator.clear();
    addSystemForm.hidden = false;
  };
  document.getElementById("cancel-add-system").onclick = () => {
    addSystemForm.reset();
    systemValidator.clear();
    addSystemForm.hidden = true;
  };
  addSystemForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!systemValidator.validate()) return;
    const fd = new FormData(addSystemForm);
    const generateCode = Boolean(fd.get("generate_code"));
    const payload = {
      system_key: String(fd.get("system_key") || "").trim(),
      name: String(fd.get("name") || "").trim(),
      base_url: String(fd.get("base_url") || "").trim(),
      auth_scheme: fd.get("auth_scheme") || "none",
      auth_env_var: String(fd.get("auth_env_var") || "").trim(),
      description: String(fd.get("description") || "").trim(),
      sync_filesystem: generateCode,
    };

    systemValidator.setSubmitting(true, "Creating...");
    try {
      const created = await apiFetch("/api/v1/admin/systems", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const out = document.getElementById("executor-output");
      if (created.filesystem_sync?.stdout) {
        out.hidden = false;
        out.textContent = created.filesystem_sync.stdout;
      }
      addSystemForm.reset();
      addSystemForm.hidden = true;
      showToast(`System '${payload.name}' created.`, "success");
      await loadSystems();
    } catch (err) {
      systemValidator.applyBackendError(err);
      showToast(err.message, "error");
    } finally {
      systemValidator.setSubmitting(false);
    }
  });

  document.getElementById("btn-add-endpoint").onclick = () => {
    endpointValidator.clear();
    addEpParamsList.innerHTML = "";
    addEndpointForm.hidden = false;
  };
  document.getElementById("cancel-add-endpoint").onclick = () => {
    addEndpointForm.reset();
    endpointValidator.clear();
    addEndpointForm.hidden = true;
  };
  addEndpointForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!selectedSystemId || !endpointValidator.validate()) return;
    const fd = new FormData(addEndpointForm);
    const generateCode = Boolean(fd.get("generate_code"));
    const body = {
      name: String(fd.get("name") || "").trim(),
      method: fd.get("method"),
      path: String(fd.get("path") || "").trim(),
      timeout_seconds: Number(fd.get("timeout_seconds") || 30),
      description: String(fd.get("description") || "").trim(),
      register_as_tool: Boolean(fd.get("register_as_tool")),
      delete_permitted: Boolean(fd.get("delete_permitted")),
      sync_filesystem: generateCode,
      parameters: collectParams(addEpParamsList),
    };

    endpointValidator.setSubmitting(true, "Saving...");
    try {
      const created = await apiFetch(`/api/v1/admin/systems/${selectedSystemId}/endpoints`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const out = document.getElementById("executor-output");
      if (created.filesystem_sync?.stdout) {
        out.hidden = false;
        out.textContent = created.filesystem_sync.stdout;
      }
      addEndpointForm.reset();
      addEndpointForm.hidden = true;
      showToast(`Endpoint '${body.name}' saved.`, "success");
      await openSystemDetails(selectedSystemId);
    } catch (err) {
      endpointValidator.applyBackendError(err);
      showToast(err.message, "error");
    } finally {
      endpointValidator.setSubmitting(false);
    }
  });

  // Skills
  async function loadSkills() {
    const data = await apiFetch("/api/v1/admin/skills");
    const tbody = document.getElementById("skills-body");
    tbody.innerHTML = "";
    (data.items || []).forEach((sk) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><code>${sk.skill_key}</code></td>
        <td>${sk.name}</td>
        <td>${sk.is_enabled ? "Enabled" : "Disabled"}</td>
        <td>v${sk.version}</td>
        <td class="row-actions">
          <button type="button" class="btn btn-outline btn-sm" data-act="test">Test</button>
          <button type="button" class="btn btn-outline btn-sm" data-act="toggle">${sk.is_enabled ? "Disable" : "Enable"}</button>
          <button type="button" class="btn btn-danger btn-sm" data-act="del">Delete</button>
        </td>
      `;
      tr.querySelector('[data-act="test"]').onclick = async () => {
        try {
          const res = await apiFetch(`/api/v1/admin/skills/${sk.id}/test`, { method: "POST" });
          showToast(
            res.valid ? "Skill passed validation." : `Issues: ${res.issues.join("; ")}`,
            res.valid ? "success" : "error"
          );
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      tr.querySelector('[data-act="toggle"]').onclick = async () => {
        try {
          await apiFetch(`/api/v1/admin/skills/${sk.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ is_enabled: !sk.is_enabled }),
          });
          showToast(`Skill '${sk.name}' updated.`, "success");
          await loadSkills();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      tr.querySelector('[data-act="del"]').onclick = async () => {
        if (!confirm(`Delete skill '${sk.name}'?`)) return;
        try {
          await apiFetch(`/api/v1/admin/skills/${sk.id}`, { method: "DELETE" });
          showToast(`Skill '${sk.name}' deleted.`, "success");
          await loadSkills();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      tbody.appendChild(tr);
    });
  }
  document.getElementById("toggle-add-skill").onclick = () => {
    skillValidator.clear();
    addSkillForm.hidden = !addSkillForm.hidden;
  };
  document.getElementById("cancel-add-skill").onclick = () => {
    addSkillForm.reset();
    skillValidator.clear();
    addSkillForm.hidden = true;
  };
  addSkillForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!skillValidator.validate()) return;
    const fd = new FormData(addSkillForm);
    const reqTools = String(fd.get("required_tools") || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    skillValidator.setSubmitting(true, "Saving...");
    try {
      await apiFetch("/api/v1/admin/skills", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          skill_key: String(fd.get("skill_key") || "").trim(),
          name: String(fd.get("name") || "").trim(),
          description: String(fd.get("description") || "").trim(),
          instructions: String(fd.get("instructions") || "").trim(),
          required_tools: reqTools,
        }),
      });
      addSkillForm.reset();
      addSkillForm.hidden = true;
      showToast("Skill created.", "success");
      await loadSkills();
    } catch (err) {
      skillValidator.applyBackendError(err);
      showToast(err.message, "error");
    } finally {
      skillValidator.setSubmitting(false);
    }
  });

  // Tools
  async function loadTools() {
    const data = await apiFetch("/api/v1/admin/tools");
    const tbody = document.getElementById("tools-body");
    tbody.innerHTML = "";
    (data.items || []).forEach((tl) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><code>${tl.tool_name}</code></td>
        <td>${tl.system_key}</td>
        <td><code>${tl.endpoint_path || "-"}</code></td>
        <td>${(tl.allowed_roles || []).join(", ")}</td>
        <td>${tl.is_enabled ? "Enabled" : "Disabled"}</td>
        <td class="row-actions">
          <button type="button" class="btn btn-outline btn-sm" data-act="toggle">${tl.is_enabled ? "Disable" : "Enable"}</button>
          <button type="button" class="btn btn-danger btn-sm" data-act="del">Delete</button>
        </td>
      `;
      tr.querySelector('[data-act="toggle"]').onclick = async () => {
        try {
          await apiFetch(`/api/v1/admin/tools/${tl.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ is_enabled: !tl.is_enabled }),
          });
          showToast(`Tool '${tl.tool_name}' updated.`, "success");
          await loadTools();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      tr.querySelector('[data-act="del"]').onclick = async () => {
        if (!confirm(`Delete tool '${tl.tool_name}'?`)) return;
        try {
          await apiFetch(`/api/v1/admin/tools/${tl.id}`, { method: "DELETE" });
          showToast(`Tool '${tl.tool_name}' deleted.`, "success");
          await loadTools();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      tbody.appendChild(tr);
    });
  }

  // Users & Roles
  async function loadUsers() {
    const data = await apiFetch("/api/v1/admin/users");
    const tbody = document.getElementById("users-body");
    tbody.innerHTML = "";
    (data.items || []).forEach((u) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${u.id}</td>
        <td>${u.name}</td>
        <td><code>${u.email}</code></td>
        <td><strong>${u.role}</strong></td>
        <td>${u.is_active ? "Active" : "Inactive"}</td>
        <td>${u.last_login_at || "-"}</td>
        <td class="row-actions">
          <button type="button" class="btn btn-outline btn-sm" data-act="toggle">${u.is_active ? "Deactivate" : "Activate"}</button>
          <button type="button" class="btn btn-outline btn-sm" data-act="role">Make ${u.role === "admin" ? "user" : "admin"}</button>
        </td>
      `;
      tr.querySelector('[data-act="toggle"]').onclick = async () => {
        if (u.is_active && !confirm(`Deactivate user '${u.email}'?`)) return;
        try {
          await apiFetch(`/api/v1/admin/users/${u.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ is_active: !u.is_active }),
          });
          showToast(`User '${u.email}' updated.`, "success");
          await loadUsers();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      tr.querySelector('[data-act="role"]').onclick = async () => {
        const nextRole = u.role === "admin" ? "user" : "admin";
        if (!confirm(`Change '${u.email}' role to '${nextRole}'?`)) return;
        try {
          await apiFetch(`/api/v1/admin/users/${u.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ role: nextRole }),
          });
          showToast(`Role updated to '${nextRole}'.`, "success");
          await loadUsers();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      tbody.appendChild(tr);
    });
  }
  document.getElementById("toggle-add-user").onclick = () => {
    userValidator.clear();
    addUserForm.hidden = !addUserForm.hidden;
  };
  document.getElementById("cancel-add-user").onclick = () => {
    addUserForm.reset();
    userValidator.clear();
    addUserForm.hidden = true;
  };
  addUserForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!userValidator.validate()) return;
    const fd = new FormData(addUserForm);
    userValidator.setSubmitting(true, "Creating...");
    try {
      await apiFetch("/api/v1/admin/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: String(fd.get("name") || "").trim(),
          email: String(fd.get("email") || "").trim(),
          password: String(fd.get("password") || ""),
          role: fd.get("role") || "user",
        }),
      });
      addUserForm.reset();
      addUserForm.hidden = true;
      showToast("User created.", "success");
      await loadUsers();
    } catch (err) {
      userValidator.applyBackendError(err);
      showToast(err.message, "error");
    } finally {
      userValidator.setSubmitting(false);
    }
  });

  // Execution Center
  async function loadExecutions() {
    const data = await apiFetch("/api/v1/admin/executions");
    const tbody = document.getElementById("executions-body");
    tbody.innerHTML = "";
    (data.items || []).forEach((job) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>#${job.id}</td>
        <td><code>${job.command_type}</code></td>
        <td>${job.target_system || "-"}</td>
        <td>${job.initiated_by}</td>
        <td><strong>${job.status}</strong></td>
        <td class="row-actions">
          ${job.git_diff ? '<button type="button" class="btn btn-outline btn-sm" data-act="diff">Diff</button>' : ""}
          ${job.status === "AWAITING_APPROVAL" ? '<button type="button" class="btn btn-primary btn-sm" data-act="approve">Approve</button>' : ""}
          ${job.status === "COMPLETED" ? '<button type="button" class="btn btn-outline btn-sm" data-act="rollback">Rollback</button>' : ""}
        </td>
      `;
      const diffBtn = tr.querySelector('[data-act="diff"]');
      if (diffBtn) {
        diffBtn.onclick = () => {
          const box = document.getElementById("execution-diff-box");
          box.hidden = false;
          box.textContent = job.git_diff;
        };
      }
      const approveBtn = tr.querySelector('[data-act="approve"]');
      if (approveBtn) {
        approveBtn.onclick = async () => {
          try {
            await apiFetch(`/api/v1/admin/executions/${job.id}/approval`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ decision: "APPROVED", comment: "Approved via dashboard" }),
            });
            showToast(`Job #${job.id} approved.`, "success");
            await loadExecutions();
          } catch (err) {
            showToast(err.message, "error");
          }
        };
      }
      const rbBtn = tr.querySelector('[data-act="rollback"]');
      if (rbBtn) {
        rbBtn.onclick = async () => {
          if (!confirm(`Roll back job #${job.id}?`)) return;
          try {
            await apiFetch(`/api/v1/admin/executions/${job.id}/rollback`, { method: "POST" });
            showToast(`Job #${job.id} rolled back.`, "success");
            await loadExecutions();
          } catch (err) {
            showToast(err.message, "error");
          }
        };
      }
      tbody.appendChild(tr);
    });
  }
  document.getElementById("refresh-executions").onclick = loadExecutions;

  // Runtime Config (non-secret)
  async function loadConfig() {
    const cfg = await apiFetch("/api/v1/admin/config");
    configValidator.clear();
    document.getElementById("cfg-ai-provider").value = cfg.ai_provider;
    document.getElementById("cfg-gemini-model").value = cfg.gemini_model;
    document.getElementById("cfg-claude-model").value = cfg.claude_model;
    document.getElementById("cfg-top-k").value = cfg.vector_top_k;
    document.getElementById("cfg-cache-ttl").value = cfg.cache_ttl_seconds;
    document.getElementById("cfg-ans-ttl").value = cfg.answer_cache_ttl_seconds;
    document.getElementById("secrets-status-panel").innerHTML = `
      <h4>Static Environment Secrets Status (Read-Only)</h4>
      <p class="muted">Secrets remain strictly in <code>.env</code> and are never editable or exposed here.</p>
      <pre>${JSON.stringify(cfg.secrets_status, null, 2)}</pre>
    `;
  }
  document.getElementById("reset-config-btn").onclick = loadConfig;
  runtimeConfigForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!configValidator.validate()) return;
    const body = {
      ai_provider: document.getElementById("cfg-ai-provider").value,
      gemini_model: document.getElementById("cfg-gemini-model").value.trim(),
      claude_model: document.getElementById("cfg-claude-model").value.trim(),
      vector_top_k: Number(document.getElementById("cfg-top-k").value),
      cache_ttl_seconds: Number(document.getElementById("cfg-cache-ttl").value),
      answer_cache_ttl_seconds: Number(document.getElementById("cfg-ans-ttl").value),
    };
    configValidator.setSubmitting(true, "Saving...");
    try {
      await apiFetch("/api/v1/admin/config", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      await loadConfig();
      showToast("Runtime configuration updated.", "success");
    } catch (err) {
      configValidator.applyBackendError(err);
      showToast(err.message, "error");
    } finally {
      configValidator.setSubmitting(false);
    }
  });

  // Audit Logs
  async function loadAudit() {
    const data = await apiFetch("/api/v1/admin/audit/logs");
    const tbody = document.getElementById("audit-body");
    tbody.innerHTML = "";
    (data.items || []).forEach((log) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${log.created_at}</td>
        <td>${log.actor_id} (${log.actor_role})</td>
        <td><code>${log.action}</code></td>
        <td>${log.resource_type}</td>
        <td>${log.resource_id}</td>
      `;
      tbody.appendChild(tr);
    });
  }
  document.getElementById("refresh-audit").onclick = loadAudit;

  verifyAdminSession();
})();
