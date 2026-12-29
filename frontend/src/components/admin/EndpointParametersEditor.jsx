import React, { useState } from 'react';
import { Button } from '../common/Button';

export const PARAM_TYPES = [
  'string',
  'integer',
  'number',
  'boolean',
  'date',
  'datetime',
  'array',
  'object',
];

export const PARAM_LOCATIONS = ['query', 'path', 'body'];

export function createEmptyParameter() {
  return {
    name: '',
    type: 'string',
    location: 'query',
    description: '',
    required: false,
    default: '',
    validation: {
      enumText: '',
      min: '',
      max: '',
      pattern: '',
    },
  };
}

/**
 * Parse endpoint parameters from DB/API (JSON string, canonical list, or legacy dict)
 * into the editable form representation.
 */
export function parseEndpointParameters(raw) {
  if (!raw) return [];
  let parsed = raw;
  if (typeof raw === 'string') {
    try {
      parsed = JSON.parse(raw);
    } catch {
      return [];
    }
  }

  const toFormItem = (item) => {
    const val = item.validation && typeof item.validation === 'object' ? item.validation : {};
    let defaultStr = '';
    if (item.default !== null && item.default !== undefined) {
      defaultStr =
        typeof item.default === 'object' ? JSON.stringify(item.default) : String(item.default);
    }
    return {
      name: String(item.name || ''),
      type: PARAM_TYPES.includes(item.type) ? item.type : 'string',
      location: PARAM_LOCATIONS.includes(item.location) ? item.location : 'query',
      description: String(item.description || ''),
      required: Boolean(item.required) || item.location === 'path',
      default: defaultStr,
      validation: {
        enumText: Array.isArray(val.enum) ? val.enum.join(', ') : '',
        min: val.min !== undefined && val.min !== null ? String(val.min) : '',
        max: val.max !== undefined && val.max !== null ? String(val.max) : '',
        pattern: val.pattern ? String(val.pattern) : '',
      },
    };
  };

  if (Array.isArray(parsed)) {
    return parsed.filter((x) => x && typeof x === 'object' && x.name).map(toFormItem);
  }

  if (parsed && typeof parsed === 'object') {
    if (parsed.properties && typeof parsed.properties === 'object') {
      const reqSet = new Set(Array.isArray(parsed.required) ? parsed.required : []);
      return Object.entries(parsed.properties).map(([name, spec]) =>
        toFormItem({
          name,
          ...(spec && typeof spec === 'object' ? spec : {}),
          required: reqSet.has(name),
        })
      );
    }
    return Object.entries(parsed).map(([name, hint]) => {
      const text = String(hint || '').toLowerCase();
      let type = 'string';
      if (text.includes('datetime')) type = 'datetime';
      else if (text.includes('date') || text.includes('yyyy-mm-dd')) type = 'date';
      else if (text.includes('bool')) type = 'boolean';
      else if (text.includes('int')) type = 'integer';
      else if (text.includes('float') || text.includes('number')) type = 'number';
      else if (text.includes('array') || text.includes('list')) type = 'array';
      else if (text.includes('object') || text.includes('dict')) type = 'object';
      return toFormItem({
        name,
        type,
        location: 'query',
        description: hint ? String(hint) : '',
        required: !text.includes('optional'),
      });
    });
  }

  return [];
}

/**
 * Convert editable UI parameter rows into the canonical backend payload list.
 */
export function serializeParametersForSubmit(params) {
  return (params || [])
    .filter((p) => p.name && p.name.trim())
    .map((p) => {
      const location = PARAM_LOCATIONS.includes(p.location) ? p.location : 'query';
      const required = Boolean(p.required) || location === 'path';

      let defaultVal = null;
      const rawDefault = typeof p.default === 'string' ? p.default.trim() : p.default;
      if (rawDefault !== '' && rawDefault !== null && rawDefault !== undefined) {
        if (p.type === 'array' || p.type === 'object') {
          try {
            defaultVal = typeof rawDefault === 'string' ? JSON.parse(rawDefault) : rawDefault;
          } catch {
            defaultVal = rawDefault;
          }
        } else {
          defaultVal = rawDefault;
        }
      }

      const validation = {};
      const valRules = p.validation || {};
      if (valRules.enumText && valRules.enumText.trim()) {
        validation.enum = valRules.enumText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean);
      }
      if (valRules.min !== '' && valRules.min !== undefined && valRules.min !== null) {
        const num = Number(valRules.min);
        if (!Number.isNaN(num)) validation.min = num;
      }
      if (valRules.max !== '' && valRules.max !== undefined && valRules.max !== null) {
        const num = Number(valRules.max);
        if (!Number.isNaN(num)) validation.max = num;
      }
      if (valRules.pattern && valRules.pattern.trim()) {
        validation.pattern = valRules.pattern.trim();
      }

      return {
        name: p.name.trim(),
        type: p.type,
        location,
        description: (p.description || '').trim(),
        required,
        default: defaultVal,
        validation,
      };
    });
}

export function extractPathPlaceholders(path) {
  if (!path) return [];
  const matches = [];
  const re = /\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g;
  let m;
  while ((m = re.exec(path)) !== null) {
    if (!matches.includes(m[1])) matches.push(m[1]);
  }
  return matches;
}

export function EndpointParametersEditor({ parameters, onChange, endpointPath = '' }) {
  const [expandedRules, setExpandedRules] = useState({});

  const pathPlaceholders = extractPathPlaceholders(endpointPath);
  const definedNames = new Set((parameters || []).map((p) => p.name.trim()).filter(Boolean));
  const missingPathParams = pathPlaceholders.filter((ph) => !definedNames.has(ph));

  const handleAddParam = () => {
    onChange([...(parameters || []), createEmptyParameter()]);
  };

  const handleAddMissingPathParams = () => {
    const additions = missingPathParams.map((ph) => ({
      ...createEmptyParameter(),
      name: ph,
      location: 'path',
      required: true,
    }));
    onChange([...(parameters || []), ...additions]);
  };

  const handleUpdate = (index, patch) => {
    const next = (parameters || []).map((item, idx) => {
      if (idx !== index) return item;
      const updated = { ...item, ...patch };
      if (updated.location === 'path') {
        updated.required = true;
      }
      return updated;
    });
    onChange(next);
  };

  const handleUpdateValidation = (index, patch) => {
    const next = (parameters || []).map((item, idx) =>
      idx === index
        ? { ...item, validation: { ...(item.validation || {}), ...patch } }
        : item
    );
    onChange(next);
  };

  const handleRemove = (index) => {
    onChange((parameters || []).filter((_, idx) => idx !== index));
  };

  const toggleRules = (index) => {
    setExpandedRules((prev) => ({ ...prev, [index]: !prev[index] }));
  };

  return (
    <div className="form-full param-editor">
      <div className="param-editor-header">
        <div>
          <strong>Function Parameters ({(parameters || []).length})</strong>
          <p className="muted param-hint">
            Define inputs exposed to the AI Chatbot and validated before calling the external API.
          </p>
        </div>
        <div className="row-actions">
          {missingPathParams.length > 0 && (
            <Button type="button" variant="outline" size="sm" onClick={handleAddMissingPathParams}>
              + Sync Path Params ({missingPathParams.join(', ')})
            </Button>
          )}
          <Button type="button" variant="outline" size="sm" onClick={handleAddParam}>
            + Add Parameter
          </Button>
        </div>
      </div>

      {(!parameters || parameters.length === 0) ? (
        <div className="param-empty">
          No parameters defined. Click &ldquo;+ Add Parameter&rdquo; to configure function arguments.
        </div>
      ) : (
        <div className="param-list">
          {parameters.map((param, idx) => {
            const isPath = param.location === 'path';
            const pathMismatch =
              isPath &&
              param.name.trim() &&
              pathPlaceholders.length > 0 &&
              !pathPlaceholders.includes(param.name.trim());
            const showRules = Boolean(expandedRules[idx]);

            return (
              <div key={idx} className="param-row">
                <div className="param-row-grid">
                  <label className="form-field">
                    <span>Name *</span>
                    <input
                      placeholder="e.g. employee_id"
                      value={param.name}
                      onChange={(e) => handleUpdate(idx, { name: e.target.value })}
                      required
                    />
                  </label>

                  <label className="form-field">
                    <span>Type</span>
                    <select
                      value={param.type}
                      onChange={(e) => handleUpdate(idx, { type: e.target.value })}
                    >
                      {PARAM_TYPES.map((t) => (
                        <option key={t} value={t}>
                          {t}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="form-field">
                    <span>Location</span>
                    <select
                      value={param.location}
                      onChange={(e) => handleUpdate(idx, { location: e.target.value })}
                    >
                      {PARAM_LOCATIONS.map((loc) => (
                        <option key={loc} value={loc}>
                          {loc}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="form-field">
                    <span>Default Value</span>
                    <input
                      placeholder={
                        param.type === 'array'
                          ? '["a", "b"]'
                          : param.type === 'object'
                            ? '{"key": "val"}'
                            : 'Optional default'
                      }
                      value={param.default}
                      onChange={(e) => handleUpdate(idx, { default: e.target.value })}
                    />
                  </label>

                  <label className="form-field param-desc-field">
                    <span>Description (for AI)</span>
                    <input
                      placeholder="What this parameter represents"
                      value={param.description}
                      onChange={(e) => handleUpdate(idx, { description: e.target.value })}
                    />
                  </label>
                </div>

                {pathMismatch && (
                  <p className="param-warn">
                    Path parameter &ldquo;{param.name}&rdquo; does not match any {'{param}'} in path{' '}
                    <code>{endpointPath}</code>.
                  </p>
                )}

                <div className="param-row-footer">
                  <label className="checkbox-row">
                    <input
                      type="checkbox"
                      checked={Boolean(param.required) || isPath}
                      disabled={isPath}
                      onChange={(e) => handleUpdate(idx, { required: e.target.checked })}
                    />
                    Required {isPath ? '(locked for path)' : ''}
                  </label>

                  <div className="row-actions">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => toggleRules(idx)}
                    >
                      {showRules ? 'Hide Rules' : 'Validation Rules'}
                    </Button>
                    <Button
                      type="button"
                      variant="danger"
                      size="sm"
                      onClick={() => handleRemove(idx)}
                    >
                      Remove
                    </Button>
                  </div>
                </div>

                {showRules && (
                  <div className="param-validation-grid">
                    <label className="form-field">
                      <span>Allowed Values (enum, comma-separated)</span>
                      <input
                        placeholder="e.g. active, inactive"
                        value={param.validation?.enumText || ''}
                        onChange={(e) =>
                          handleUpdateValidation(idx, { enumText: e.target.value })
                        }
                      />
                    </label>
                    <label className="form-field">
                      <span>Min (number/integer)</span>
                      <input
                        type="number"
                        step="any"
                        placeholder="Optional"
                        value={param.validation?.min ?? ''}
                        onChange={(e) => handleUpdateValidation(idx, { min: e.target.value })}
                      />
                    </label>
                    <label className="form-field">
                      <span>Max (number/integer)</span>
                      <input
                        type="number"
                        step="any"
                        placeholder="Optional"
                        value={param.validation?.max ?? ''}
                        onChange={(e) => handleUpdateValidation(idx, { max: e.target.value })}
                      />
                    </label>
                    <label className="form-field">
                      <span>Regex Pattern (string)</span>
                      <input
                        placeholder="e.g. ^[A-Z]{2}-\d+$"
                        value={param.validation?.pattern || ''}
                        onChange={(e) =>
                          handleUpdateValidation(idx, { pattern: e.target.value })
                        }
                      />
                    </label>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
