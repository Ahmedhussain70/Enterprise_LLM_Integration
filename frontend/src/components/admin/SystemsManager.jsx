import React, { useCallback, useEffect, useState } from 'react';
import { systemsApi } from '../../api/systemsApi';
import { Alert } from '../common/Alert';
import { Button } from '../common/Button';
import { Chip } from '../common/Chip';
import { extractErrorMessage } from '../../utils/errors';
import {
  EndpointParametersEditor,
  parseEndpointParameters,
  serializeParametersForSubmit,
} from './EndpointParametersEditor';
import { EndpointTestModal } from './EndpointTestModal';

const INITIAL_SYSTEM_FORM = {
  system_key: '',
  name: '',
  base_url: 'http://',
  auth_scheme: 'none',
  auth_env_var: '',
  description: '',
};

const INITIAL_ENDPOINT_FORM = {
  name: '',
  method: 'GET',
  path: '',
  timeout_seconds: 30,
  description: '',
  register_as_tool: false,
  delete_permitted: false,
  parameters: [],
};

export function SystemsManager() {
  const [systems, setSystems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [showAddSystem, setShowAddSystem] = useState(false);
  const [systemForm, setSystemForm] = useState(INITIAL_SYSTEM_FORM);
  const [editingSystem, setEditingSystem] = useState(false);
  const [editSystemForm, setEditSystemForm] = useState({});

  const [selectedSystemId, setSelectedSystemId] = useState(null);
  const [details, setDetails] = useState(null);
  const [loadingDetails, setLoadingDetails] = useState(false);

  const [showAddEndpoint, setShowAddEndpoint] = useState(false);
  const [endpointForm, setEndpointForm] = useState(INITIAL_ENDPOINT_FORM);
  const [editingEndpointId, setEditingEndpointId] = useState(null);
  const [editEndpointForm, setEditEndpointForm] = useState({});

  const [executorOutput, setExecutorOutput] = useState(null);
  const [testingEndpoint, setTestingEndpoint] = useState(null);

  const loadSystems = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await systemsApi.listSystems();
      setSystems(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load systems.'));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadSystemDetails = useCallback(async (systemId) => {
    setSelectedSystemId(systemId);
    setLoadingDetails(true);
    setError('');
    setEditingSystem(false);
    setEditingEndpointId(null);
    try {
      const data = await systemsApi.getSystemDetails(systemId);
      setDetails(data);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load system details.'));
    } finally {
      setLoadingDetails(false);
    }
  }, []);

  useEffect(() => {
    loadSystems();
  }, [loadSystems]);

  const handleCreateSystem = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      await systemsApi.createSystem(systemForm);
      setSystemForm(INITIAL_SYSTEM_FORM);
      setShowAddSystem(false);
      setSuccess('System created successfully.');
      await loadSystems();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to create system.'));
    }
  };

  const handleStartEditSystem = () => {
    const sys = details?.system;
    if (!sys) return;
    setEditSystemForm({
      name: sys.name || '',
      base_url: sys.base_url || '',
      auth_scheme: sys.auth_scheme || 'none',
      auth_env_var: sys.auth_env_var || '',
      description: sys.description || '',
    });
    setEditingSystem(true);
  };

  const handleSaveEditSystem = async (e) => {
    e.preventDefault();
    if (!selectedSystemId) return;
    setError('');
    setSuccess('');
    try {
      await systemsApi.updateSystem(selectedSystemId, editSystemForm);
      setEditingSystem(false);
      setSuccess('System updated successfully.');
      await Promise.all([loadSystemDetails(selectedSystemId), loadSystems()]);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update system.'));
    }
  };

  const handleToggleSystem = async () => {
    const sys = details?.system;
    if (!sys) return;
    setError('');
    try {
      await systemsApi.updateSystem(sys.id, { is_enabled: !sys.is_enabled });
      await Promise.all([loadSystemDetails(sys.id), loadSystems()]);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to toggle system status.'));
    }
  };

  const handleDeleteSystem = async () => {
    const sys = details?.system;
    if (!sys) return;
    setError('');
    try {
      const deps = await systemsApi.getSystemDependencies(sys.id);
      const count =
        (deps?.dependencies?.endpoints?.length || 0) +
        (deps?.dependencies?.tools?.length || 0) +
        (deps?.dependencies?.skills?.length || 0);
      if (!window.confirm(`Delete system '${sys.system_key}'? Dependent items: ${count}.`)) return;
      await systemsApi.deleteSystem(sys.id, true);
      setDetails(null);
      setSelectedSystemId(null);
      setExecutorOutput(null);
      setSuccess(`System '${sys.system_key}' deleted.`);
      await loadSystems();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete system.'));
    }
  };

  const handleCreateEndpoint = async (e) => {
    e.preventDefault();
    if (!selectedSystemId) return;
    setError('');
    setSuccess('');
    try {
      await systemsApi.createEndpoint(selectedSystemId, {
        ...endpointForm,
        timeout_seconds: Number(endpointForm.timeout_seconds || 30),
        parameters: serializeParametersForSubmit(endpointForm.parameters),
      });
      setEndpointForm(INITIAL_ENDPOINT_FORM);
      setShowAddEndpoint(false);
      setSuccess('Endpoint created successfully.');
      await Promise.all([loadSystemDetails(selectedSystemId), loadSystems()]);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to create endpoint.'));
    }
  };

  const handleStartEditEndpoint = (ep) => {
    setEditingEndpointId(ep.id);
    setEditEndpointForm({
      name: ep.name || '',
      method: ep.method || 'GET',
      path: ep.path || '',
      timeout_seconds: ep.timeout_seconds || 30,
      description: ep.description || '',
      delete_permitted: Boolean(ep.delete_permitted),
      parameters: parseEndpointParameters(ep.parameters_json),
    });
  };

  const handleSaveEditEndpoint = async (e) => {
    e.preventDefault();
    if (!editingEndpointId) return;
    setError('');
    setSuccess('');
    try {
      await systemsApi.updateEndpoint(editingEndpointId, {
        ...editEndpointForm,
        timeout_seconds: Number(editEndpointForm.timeout_seconds || 30),
        parameters: serializeParametersForSubmit(editEndpointForm.parameters),
      });
      setEditingEndpointId(null);
      setSuccess('Endpoint updated successfully.');
      await loadSystemDetails(selectedSystemId);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update endpoint.'));
    }
  };

  const handleToggleEndpoint = async (ep) => {
    setError('');
    try {
      await systemsApi.updateEndpoint(ep.id, { is_enabled: !ep.is_enabled });
      await loadSystemDetails(selectedSystemId);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to toggle endpoint.'));
    }
  };

  const handleDeleteEndpoint = async (ep) => {
    setError('');
    try {
      const deps = await systemsApi.getEndpointDependencies(ep.id);
      const depMsg = `Tools: ${deps?.dependencies?.tools?.length || 0}, Skills: ${deps?.dependencies?.skills?.length || 0}`;
      if (!window.confirm(`Delete endpoint '${ep.name}'? Dependencies (${depMsg})`)) return;
      await systemsApi.deleteEndpoint(ep.id, true);
      setSuccess(`Endpoint '${ep.name}' deleted.`);
      await Promise.all([loadSystemDetails(selectedSystemId), loadSystems()]);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete endpoint.'));
    }
  };

  const handleTestEndpoint = async (ep) => {
    const parsedParams = parseEndpointParameters(ep.parameters_json);
    if (parsedParams.length > 0) {
      setTestingEndpoint(ep);
      return;
    }
    setExecutorOutput('Executing...');
    try {
      const res = await systemsApi.executeEndpoint(ep.id, {});
      setExecutorOutput(JSON.stringify(res, null, 2));
    } catch (err) {
      setExecutorOutput(`Error: ${extractErrorMessage(err)}`);
    }
  };

  const sys = details?.system;
  const endpoints = details?.endpoints || [];

  return (
    <section className="admin-section">
      <div className="section-header">
        <h2>Systems Management</h2>
        <Button variant="primary" onClick={() => setShowAddSystem((v) => !v)}>
          {showAddSystem ? 'Close Form' : '+ Add System'}
        </Button>
      </div>

      <Alert type="error">{error}</Alert>
      <Alert type="success">{success}</Alert>

      {showAddSystem && (
        <form className="panel form-grid" onSubmit={handleCreateSystem}>
          <h3>Register New External System</h3>
          <input
            placeholder="system_key (e.g. hr)"
            value={systemForm.system_key}
            onChange={(e) => setSystemForm({ ...systemForm, system_key: e.target.value })}
            required
          />
          <input
            placeholder="Display Name (e.g. HR System)"
            value={systemForm.name}
            onChange={(e) => setSystemForm({ ...systemForm, name: e.target.value })}
            required
          />
          <input
            placeholder="Base URL"
            value={systemForm.base_url}
            onChange={(e) => setSystemForm({ ...systemForm, base_url: e.target.value })}
            required
          />
          <select
            value={systemForm.auth_scheme}
            onChange={(e) => setSystemForm({ ...systemForm, auth_scheme: e.target.value })}
          >
            <option value="none">No Auth</option>
            <option value="bearer_env">Bearer Token (Static Env Var)</option>
            <option value="bearer_user">Bearer Token (User)</option>
          </select>
          <input
            placeholder="Env Var Name (optional, e.g. DOTNET_API_TOKEN)"
            value={systemForm.auth_env_var}
            onChange={(e) => setSystemForm({ ...systemForm, auth_env_var: e.target.value })}
          />
          <input
            placeholder="Description"
            value={systemForm.description}
            onChange={(e) => setSystemForm({ ...systemForm, description: e.target.value })}
          />
          <div className="form-actions">
            <Button type="submit" variant="primary">
              Create System
            </Button>
            <Button variant="outline" onClick={() => setShowAddSystem(false)}>
              Cancel
            </Button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="empty-state">Loading systems...</div>
      ) : systems.length === 0 ? (
        <div className="empty-state">No external systems registered yet.</div>
      ) : (
        <div className="card-grid">
          {systems.map((item) => (
            <div
              key={item.id}
              className={`sys-card ${selectedSystemId === item.id ? 'selected' : ''}`}
              role="button"
              tabIndex={0}
              onClick={() => loadSystemDetails(item.id)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  loadSystemDetails(item.id);
                }
              }}
            >
              <h3>{item.name}</h3>
              <p className="muted">
                Key: <code>{item.system_key}</code> • {item.status}
              </p>
              <p className="muted">{item.base_url}</p>
              <p className="muted">
                Endpoints: {item.enabled_endpoints}/{item.registered_endpoints} • Tools:{' '}
                {item.associated_tools?.length || 0}
              </p>
            </div>
          ))}
        </div>
      )}

      {loadingDetails && <div className="panel muted">Loading system details...</div>}

      {!loadingDetails && sys && (
        <div className="panel">
          <div className="section-header">
            <div>
              <h3>
                {sys.name} ({sys.system_key})
              </h3>
              <p className="muted">
                {sys.base_url} • Auth: {sys.auth_scheme} • Status: {sys.status}
              </p>
            </div>
            <div className="row-actions">
              <Button variant="outline" onClick={handleStartEditSystem}>
                Edit System
              </Button>
              <Button variant="outline" onClick={handleToggleSystem}>
                {sys.is_enabled ? 'Disable System' : 'Enable System'}
              </Button>
              <Button variant="primary" onClick={() => setShowAddEndpoint((v) => !v)}>
                + Add Endpoint
              </Button>
              <Button variant="danger" onClick={handleDeleteSystem}>
                Delete System
              </Button>
            </div>
          </div>

          {editingSystem && (
            <form className="panel form-grid" onSubmit={handleSaveEditSystem}>
              <h4>Edit System</h4>
              <input
                placeholder="Display Name"
                value={editSystemForm.name}
                onChange={(e) => setEditSystemForm({ ...editSystemForm, name: e.target.value })}
                required
              />
              <input
                placeholder="Base URL"
                value={editSystemForm.base_url}
                onChange={(e) =>
                  setEditSystemForm({ ...editSystemForm, base_url: e.target.value })
                }
                required
              />
              <select
                value={editSystemForm.auth_scheme}
                onChange={(e) =>
                  setEditSystemForm({ ...editSystemForm, auth_scheme: e.target.value })
                }
              >
                <option value="none">No Auth</option>
                <option value="bearer_env">Bearer Token (Static Env Var)</option>
                <option value="bearer_user">Bearer Token (User)</option>
              </select>
              <input
                placeholder="Env Var Name"
                value={editSystemForm.auth_env_var}
                onChange={(e) =>
                  setEditSystemForm({ ...editSystemForm, auth_env_var: e.target.value })
                }
              />
              <input
                placeholder="Description"
                value={editSystemForm.description}
                onChange={(e) =>
                  setEditSystemForm({ ...editSystemForm, description: e.target.value })
                }
              />
              <div className="form-actions">
                <Button type="submit" variant="primary">
                  Save Changes
                </Button>
                <Button variant="outline" onClick={() => setEditingSystem(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          )}

          {showAddEndpoint && (
            <form className="panel form-grid" onSubmit={handleCreateEndpoint}>
              <h4>Add Endpoint</h4>
              <input
                placeholder="endpoint_name (snake_case)"
                value={endpointForm.name}
                onChange={(e) => setEndpointForm({ ...endpointForm, name: e.target.value })}
                required
              />
              <select
                value={endpointForm.method}
                onChange={(e) => setEndpointForm({ ...endpointForm, method: e.target.value })}
              >
                {['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
              <input
                placeholder="/api/system/resource"
                value={endpointForm.path}
                onChange={(e) => setEndpointForm({ ...endpointForm, path: e.target.value })}
                required
              />
              <input
                type="number"
                min={1}
                max={120}
                value={endpointForm.timeout_seconds}
                onChange={(e) =>
                  setEndpointForm({ ...endpointForm, timeout_seconds: e.target.value })
                }
              />
              <input
                placeholder="Description"
                value={endpointForm.description}
                onChange={(e) =>
                  setEndpointForm({ ...endpointForm, description: e.target.value })
                }
              />
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={endpointForm.register_as_tool}
                  onChange={(e) =>
                    setEndpointForm({ ...endpointForm, register_as_tool: e.target.checked })
                  }
                />
                Register as AI Tool
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={endpointForm.delete_permitted}
                  onChange={(e) =>
                    setEndpointForm({ ...endpointForm, delete_permitted: e.target.checked })
                  }
                />
                Permit DELETE
              </label>
              <EndpointParametersEditor
                parameters={endpointForm.parameters}
                endpointPath={endpointForm.path}
                onChange={(params) => setEndpointForm({ ...endpointForm, parameters: params })}
              />
              <div className="form-actions">
                <Button type="submit" variant="primary">
                  Save Endpoint
                </Button>
                <Button variant="outline" onClick={() => setShowAddEndpoint(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          )}

          {editingEndpointId && (
            <form className="panel form-grid" onSubmit={handleSaveEditEndpoint}>
              <h4>Edit Endpoint</h4>
              <input
                placeholder="endpoint_name"
                value={editEndpointForm.name}
                onChange={(e) =>
                  setEditEndpointForm({ ...editEndpointForm, name: e.target.value })
                }
                required
              />
              <select
                value={editEndpointForm.method}
                onChange={(e) =>
                  setEditEndpointForm({ ...editEndpointForm, method: e.target.value })
                }
              >
                {['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
              <input
                placeholder="/api/system/resource"
                value={editEndpointForm.path}
                onChange={(e) =>
                  setEditEndpointForm({ ...editEndpointForm, path: e.target.value })
                }
                required
              />
              <input
                type="number"
                min={1}
                max={120}
                value={editEndpointForm.timeout_seconds}
                onChange={(e) =>
                  setEditEndpointForm({ ...editEndpointForm, timeout_seconds: e.target.value })
                }
              />
              <input
                placeholder="Description"
                value={editEndpointForm.description}
                onChange={(e) =>
                  setEditEndpointForm({ ...editEndpointForm, description: e.target.value })
                }
              />
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={editEndpointForm.delete_permitted}
                  onChange={(e) =>
                    setEditEndpointForm({
                      ...editEndpointForm,
                      delete_permitted: e.target.checked,
                    })
                  }
                />
                Permit DELETE
              </label>
              <EndpointParametersEditor
                parameters={editEndpointForm.parameters}
                endpointPath={editEndpointForm.path}
                onChange={(params) =>
                  setEditEndpointForm({ ...editEndpointForm, parameters: params })
                }
              />
              <div className="form-actions">
                <Button type="submit" variant="primary">
                  Update Endpoint
                </Button>
                <Button variant="outline" onClick={() => setEditingEndpointId(null)}>
                  Cancel
                </Button>
              </div>
            </form>
          )}

          {endpoints.length === 0 ? (
            <div className="empty-state">No endpoints registered for this system.</div>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Method</th>
                    <th>Path</th>
                    <th>Parameters</th>
                    <th>Timeout</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {endpoints.map((ep) => {
                    const epParams = parseEndpointParameters(ep.parameters_json);
                    return (
                      <tr key={ep.id}>
                        <td>{ep.name}</td>
                        <td>
                          <code>{ep.method}</code>
                        </td>
                        <td>
                          <code>{ep.path}</code>
                        </td>
                        <td>
                          {epParams.length === 0 ? (
                            <span className="muted">None</span>
                          ) : (
                            <div className="param-chips">
                              {epParams.map((p) => (
                                <Chip key={p.name}>
                                  {p.name}: {p.type} ({p.location})
                                  {p.required ? '*' : ''}
                                </Chip>
                              ))}
                            </div>
                          )}
                        </td>
                        <td>{ep.timeout_seconds}s</td>
                      <td>
                        <Chip variant={ep.is_enabled ? 'ok' : 'danger'}>
                          {ep.is_enabled ? 'Enabled' : 'Disabled'}
                        </Chip>
                      </td>
                      <td>
                        <div className="row-actions">
                          <Button variant="outline" size="sm" onClick={() => handleTestEndpoint(ep)}>
                            Test
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => handleStartEditEndpoint(ep)}
                          >
                            Edit
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => handleToggleEndpoint(ep)}
                          >
                            {ep.is_enabled ? 'Disable' : 'Enable'}
                          </Button>
                          <Button
                            variant="danger"
                            size="sm"
                            onClick={() => handleDeleteEndpoint(ep)}
                          >
                            Delete
                          </Button>
                        </div>
                      </td>
                    </tr>
                  );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {executorOutput !== null && <div className="code-box">{executorOutput}</div>}

          {testingEndpoint && (
            <EndpointTestModal
              endpoint={testingEndpoint}
              onClose={() => setTestingEndpoint(null)}
              onResult={(out) => setExecutorOutput(out)}
            />
          )}
        </div>
      )}
    </section>
  );
}
