import { useState, useEffect } from 'react';
import { resolversApi } from '../../api/client';
import { useConfigStore } from '../../stores/configStore';
import type { ResolverTypeInfo, ResolverTestResult } from '../../types';

export function ResolverConfig({
  entityName,
}: {
  entityName: string | null;
}) {
  const [resolverTypes, setResolverTypes] = useState<ResolverTypeInfo[]>([]);
  const [selectedType, setSelectedType] = useState('duckdb');
  const [configValues, setConfigValues] = useState<Record<string, string>>({});
  const [testResult, setTestResult] = useState<ResolverTestResult | null>(null);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const setResolverConfig = useConfigStore((s) => s.setResolverConfig);
  const resolverConfigs = useConfigStore((s) => s.resolverConfigs);

  // Load resolver types
  useEffect(() => {
    resolversApi.getTypes().then(setResolverTypes);
  }, []);

  // Load existing config when entity changes
  useEffect(() => {
    if (!entityName) return;
    const existing = resolverConfigs.get(entityName);
    if (existing) {
      setSelectedType(existing.resolver_type);
      setConfigValues(existing.config);
    } else {
      // Default DuckDB config
      const snakeName = entityName
        .replace(/([a-z])([A-Z])/g, '$1_$2')
        .toLowerCase() + 's';
      setSelectedType('duckdb');
      setConfigValues({ table_name: snakeName });
    }
    setTestResult(null);
  }, [entityName]);

  if (!entityName) {
    return (
      <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)' }}>
        Select an entity from the list to configure its resolver.
      </div>
    );
  }

  const currentType = resolverTypes.find((t) => t.type === selectedType);

  const handleSave = async () => {
    setSaving(true);
    const config = {
      entity_name: entityName,
      resolver_type: selectedType,
      config: configValues,
      field_mapping: {},
    };
    try {
      await resolversApi.configure(config);
      setResolverConfig(entityName, { ...config, is_configured: true });
    } catch (err) {
      console.error('Save failed:', err);
    }
    setSaving(false);
  };

  const handleTest = async () => {
    setTesting(true);
    // Save first
    await handleSave();
    try {
      const result = await resolversApi.test(entityName);
      setTestResult(result);
    } catch (err) {
      setTestResult({
        entity_name: entityName,
        success: false,
        message: String(err),
        sample_data: [],
        row_count: 0,
      });
    }
    setTesting(false);
  };

  return (
    <div style={{ padding: 20, overflow: 'auto', height: '100%' }}>
      <h3 style={{ fontSize: 16, fontWeight: 600, marginBottom: 16 }}>
        Configure Resolver: <span style={{ color: 'var(--accent)' }}>{entityName}</span>
      </h3>

      {/* Resolver type selector */}
      <div className="form-group">
        <label className="form-label">Resolver Type</label>
        <select
          className="form-select"
          value={selectedType}
          onChange={(e) => {
            setSelectedType(e.target.value);
            setConfigValues({});
            setTestResult(null);
          }}
        >
          {resolverTypes.map((t) => (
            <option key={t.type} value={t.type}>{t.label}</option>
          ))}
        </select>
        {currentType && (
          <div style={{ marginTop: 4, fontSize: 12, color: 'var(--text-muted)' }}>
            {currentType.description}
          </div>
        )}
      </div>

      {/* Dynamic config form */}
      {currentType && Object.entries(currentType.config_schema).map(([key, schema]) => (
        <div className="form-group" key={key}>
          <label className="form-label">
            {schema.label}
            {schema.required && <span style={{ color: 'var(--error)' }}> *</span>}
          </label>
          <input
            className="form-input"
            type={schema.type === 'number' ? 'number' : 'text'}
            value={configValues[key] || schema.default || ''}
            placeholder={schema.default ? `Default: ${schema.default}` : ''}
            onChange={(e) =>
              setConfigValues((prev) => ({ ...prev, [key]: e.target.value }))
            }
          />
        </div>
      ))}

      {/* Actions */}
      <div style={{ display: 'flex', gap: 8, marginTop: 20 }}>
        <button className="btn primary" onClick={handleSave} disabled={saving}>
          {saving ? <><span className="spinner" /> Saving...</> : 'Save Config'}
        </button>
        <button className="btn" onClick={handleTest} disabled={testing}>
          {testing ? <><span className="spinner" /> Testing...</> : 'Test Connection'}
        </button>
      </div>

      {/* Test results */}
      {testResult && (
        <div style={{ marginTop: 20 }}>
          <div className={`alert ${testResult.success ? 'success' : 'error'}`}>
            {testResult.success ? '\u2713' : '\u2717'} {testResult.message}
            {testResult.row_count > 0 && ` (${testResult.row_count} rows)`}
          </div>

          {testResult.sample_data.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-muted)', marginBottom: 8, textTransform: 'uppercase' }}>
                Sample Data
              </div>
              <div style={{ overflow: 'auto', maxHeight: 300, border: '1px solid var(--border)', borderRadius: 'var(--radius-md)' }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      {Object.keys(testResult.sample_data[0]).map((key) => (
                        <th key={key}>{key}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {testResult.sample_data.map((row, i) => (
                      <tr key={i}>
                        {Object.values(row).map((val, j) => (
                          <td key={j}>{String(val ?? '')}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
