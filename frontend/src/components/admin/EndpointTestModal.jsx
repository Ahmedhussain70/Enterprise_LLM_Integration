import React, { useMemo, useState } from 'react';
import { systemsApi } from '../../api/systemsApi';
import { extractErrorMessage } from '../../utils/errors';
import { Alert } from '../common/Alert';
import { Button } from '../common/Button';
import { Chip } from '../common/Chip';
import { parseEndpointParameters } from './EndpointParametersEditor';

function coerceInputValue(raw, type) {
  if (raw === '' || raw === null || raw === undefined) return undefined;
  if (type === 'integer') {
    const n = Number.parseInt(String(raw), 10);
    return Number.isNaN(n) ? raw : n;
  }
  if (type === 'number') {
    const n = Number(raw);
    return Number.isNaN(n) ? raw : n;
  }
  if (type === 'boolean') {
    if (raw === true || raw === 'true') return true;
    if (raw === false || raw === 'false') return false;
    return undefined;
  }
  if (type === 'array' || type === 'object') {
    if (typeof raw === 'string') {
      return JSON.parse(raw);
    }
    return raw;
  }
  return String(raw);
}

export function EndpointTestModal({ endpoint, onClose, onResult }) {
  const paramDefs = useMemo(
    () => parseEndpointParameters(endpoint?.parameters_json),
    [endpoint]
  );

  const [values, setValues] = useState(() => {
    const initial = {};
    for (const p of paramDefs) {
      initial[p.name] = p.default || '';
    }
    return initial;
  });

  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [output, setOutput] = useState(null);

  if (!endpoint) return null;

  const handleChange = (name, val) => {
    setValues((prev) => ({ ...prev, [name]: val }));
  };

  const handleRun = async (e) => {
    e.preventDefault();
    setError('');
    setRunning(true);

    try {
      const params = {};
      const body = {};
      let hasBody = false;

      for (const p of paramDefs) {
        const raw = values[p.name];
        if (raw === '' || raw === null || raw === undefined) {
          continue;
        }
        let coerced;
        try {
          coerced = coerceInputValue(raw, p.type);
        } catch {
          setError(`Parameter '${p.name}' must be valid JSON for type '${p.type}'.`);
          setRunning(false);
          return;
        }
        if (coerced === undefined) continue;

        if (p.location === 'body') {
          body[p.name] = coerced;
          hasBody = true;
        } else {
          params[p.name] = coerced;
        }
      }

      const res = await systemsApi.executeEndpoint(
        endpoint.id,
        params,
        hasBody ? body : undefined
      );
      const formatted = JSON.stringify(res, null, 2);
      setOutput(formatted);
      if (onResult) onResult(formatted);
    } catch (err) {
      const msg = extractErrorMessage(err, 'Endpoint execution failed.');
      setError(msg);
      if (onResult) onResult(`Error: ${msg}`);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true">
      <div className="modal-card">
        <div className="section-header">
          <div>
            <h3>Test Endpoint: {endpoint.name}</h3>
            <p className="muted">
              <code>
                {endpoint.method} {endpoint.path}
              </code>
            </p>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={onClose}>
            Close
          </Button>
        </div>

        <Alert type="error">{error}</Alert>

        <form className="form-grid" onSubmit={handleRun}>
          {paramDefs.map((p) => {
            const val = values[p.name] ?? '';
            const enumVals = p.validation?.enumText
              ? p.validation.enumText
                  .split(',')
                  .map((s) => s.trim())
                  .filter(Boolean)
              : [];

            return (
              <label key={p.name} className="form-field form-full">
                <div className="param-test-label">
                  <span>
                    <code>{p.name}</code>
                    {p.required && <span className="param-req"> *</span>}
                  </span>
                  <span className="row-actions">
                    <Chip>{p.type}</Chip>
                    <Chip>{p.location}</Chip>
                  </span>
                </div>

                {p.description && <small className="muted">{p.description}</small>}

                {enumVals.length > 0 ? (
                  <select
                    value={val}
                    required={p.required}
                    onChange={(e) => handleChange(p.name, e.target.value)}
                  >
                    <option value="">-- Select value --</option>
                    {enumVals.map((opt) => (
                      <option key={opt} value={opt}>
                        {opt}
                      </option>
                    ))}
                  </select>
                ) : p.type === 'boolean' ? (
                  <select
                    value={val}
                    required={p.required}
                    onChange={(e) => handleChange(p.name, e.target.value)}
                  >
                    <option value="">-- Select boolean --</option>
                    <option value="true">true</option>
                    <option value="false">false</option>
                  </select>
                ) : p.type === 'array' || p.type === 'object' ? (
                  <textarea
                    rows={3}
                    required={p.required}
                    placeholder={p.type === 'array' ? '["item1", "item2"]' : '{"key": "value"}'}
                    value={val}
                    onChange={(e) => handleChange(p.name, e.target.value)}
                  />
                ) : (
                  <input
                    type={
                      p.type === 'integer' || p.type === 'number'
                        ? 'number'
                        : p.type === 'date'
                          ? 'date'
                          : 'text'
                    }
                    step={p.type === 'integer' ? '1' : p.type === 'number' ? 'any' : undefined}
                    required={p.required}
                    placeholder={
                      p.type === 'datetime'
                        ? 'YYYY-MM-DDTHH:MM:SSZ'
                        : p.default
                          ? `Default: ${p.default}`
                          : `Enter ${p.type}`
                    }
                    value={val}
                    onChange={(e) => handleChange(p.name, e.target.value)}
                  />
                )}
              </label>
            );
          })}

          <div className="form-actions">
            <Button type="submit" variant="primary" disabled={running}>
              {running ? 'Executing...' : 'Run Endpoint'}
            </Button>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
          </div>
        </form>

        {output !== null && <div className="code-box">{output}</div>}
      </div>
    </div>
  );
}
