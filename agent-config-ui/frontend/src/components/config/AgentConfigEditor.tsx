import { useState } from 'react';
import { useConfigStore } from '../../stores/configStore';
import { configApi } from '../../api/client';
import type { AgentConfigExport, AgentConfigPreview } from '../../types';

export function AgentConfigEditor() {
  const agentMetadata = useConfigStore((s) => s.agentMetadata);
  const setAgentMetadata = useConfigStore((s) => s.setAgentMetadata);
  const selectedClasses = useConfigStore((s) => s.selectedClasses);
  const resolverConfigs = useConfigStore((s) => s.resolverConfigs);

  const [preview, setPreview] = useState<AgentConfigPreview | null>(null);
  const [loading, setLoading] = useState(false);
  const [saveResult, setSaveResult] = useState<{ app_directory: string; files_created: string[] } | null>(null);
  const [activeTab, setActiveTab] = useState<'python' | 'json'>('python');
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const buildExport = (): AgentConfigExport => ({
    metadata: agentMetadata,
    selected_classes: Array.from(selectedClasses.keys()),
    resolver_configs: Array.from(resolverConfigs.values()),
    ontology_source: 'fibo',
  });

  const handlePreview = async () => {
    setLoading(true);
    setPreviewError(null);
    setPreview(null);
    try {
      const result = await configApi.preview(buildExport());
      setPreview(result);
    } catch (err: any) {
      console.error('Preview failed:', err);
      const errorMsg = err?.response?.data?.detail || err?.message || 'Unknown error occurred during preview generation';
      setPreviewError(errorMsg);
    }
    setLoading(false);
  };

  const handleSave = async () => {
    setLoading(true);
    setSaveError(null);
    setSaveResult(null);
    try {
      const result = await configApi.save(buildExport());
      setSaveResult({
        app_directory: result.app_directory,
        files_created: result.files_created
      });
    } catch (err: any) {
      console.error('Save failed:', err);
      const errorMsg = err?.response?.data?.detail || err?.message || 'Unknown error occurred during save operation';
      setSaveError(errorMsg);
    }
    setLoading(false);
  };

  return (
    <div className="export-layout">
      {/* Left: Config form */}
      <div className="panel" style={{ borderRight: '1px solid var(--border)' }}>
        <div className="panel-header">
          <h2>Agent Settings</h2>
        </div>
        <div className="panel-body" style={{ padding: 16 }}>
          <div className="form-group">
            <label className="form-label">Agent Name</label>
            <input
              className="form-input"
              value={agentMetadata.name}
              onChange={(e) => setAgentMetadata({ name: e.target.value })}
              placeholder="My FIBO Agent"
            />
          </div>

          <div className="form-group">
            <label className="form-label">Instructions</label>
            <textarea
              className="form-textarea"
              value={agentMetadata.instructions}
              onChange={(e) => setAgentMetadata({ instructions: e.target.value })}
              placeholder="Agent for querying financial data..."
              rows={4}
            />
          </div>

          <div className="form-group">
            <label className="form-label">Cache Type</label>
            <select
              className="form-select"
              value={agentMetadata.cache_type}
              onChange={(e) => setAgentMetadata({ cache_type: e.target.value as 'memory' | 'redis' })}
            >
              <option value="memory">In-Memory</option>
              <option value="redis">Redis</option>
            </select>
          </div>

          {agentMetadata.cache_type === 'redis' && (
            <div className="form-group">
              <label className="form-label">Redis URL</label>
              <input
                className="form-input"
                value={agentMetadata.cache_url || ''}
                onChange={(e) => setAgentMetadata({ cache_url: e.target.value })}
                placeholder="redis://localhost:6379/0"
              />
            </div>
          )}

          {/* Summary */}
          <div style={{ marginTop: 20, padding: 12, background: 'var(--bg-tertiary)', borderRadius: 'var(--radius-md)' }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-muted)', marginBottom: 8, textTransform: 'uppercase' }}>
              Config Summary
            </div>
            <div style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.8 }}>
              <div>&#x25C6; <strong>{selectedClasses.size}</strong> ontology classes selected</div>
              <div>&#x25C6; <strong>{resolverConfigs.size}</strong> resolvers configured</div>
              <div>&#x25C6; Cache: <strong>{agentMetadata.cache_type}</strong></div>
            </div>
          </div>
        </div>

        <div className="panel-footer" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <button
            className="btn primary"
            style={{ width: '100%', justifyContent: 'center' }}
            onClick={handlePreview}
            disabled={loading || selectedClasses.size === 0}
          >
            {loading ? <><span className="spinner" /> Generating...</> : 'Preview Config'}
          </button>
          <button
            className="btn success"
            style={{ width: '100%', justifyContent: 'center' }}
            onClick={handleSave}
            disabled={loading || selectedClasses.size === 0}
          >
            Save to Disk
          </button>
        </div>
      </div>

      {/* Right: Preview */}
      <div style={{ display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        <div className="tabs">
          <button
            className={`tab ${activeTab === 'python' ? 'active' : ''}`}
            onClick={() => setActiveTab('python')}
          >
            Python Code
          </button>
          <button
            className={`tab ${activeTab === 'json' ? 'active' : ''}`}
            onClick={() => setActiveTab('json')}
          >
            JSON Config
          </button>
        </div>

        {saveResult && (
          <div className="alert success" style={{ margin: 16, marginBottom: 0 }}>
            <div style={{ marginBottom: 8 }}>
              <strong>&#x2713; Application Generated Successfully!</strong>
            </div>
            <div style={{ fontSize: 12, marginBottom: 4 }}>
              Directory: <code style={{ fontSize: 11 }}>{saveResult.app_directory}</code>
            </div>
            <details style={{ marginTop: 8, fontSize: 12 }}>
              <summary style={{ cursor: 'pointer', userSelect: 'none' }}>
                Files created ({saveResult.files_created.length})
              </summary>
              <ul style={{ marginTop: 4, paddingLeft: 20, fontSize: 11 }}>
                {saveResult.files_created.map((file, i) => (
                  <li key={i}><code>{file}</code></li>
                ))}
              </ul>
            </details>
          </div>
        )}

        {saveError && (
          <div className="alert error" style={{ margin: 16, marginBottom: 0 }}>
            <div style={{ marginBottom: 8 }}>
              <strong>&#x2717; Save Failed:</strong> {saveError}
            </div>
            <button
              className="btn small"
              onClick={handleSave}
              disabled={loading}
              style={{ marginTop: 4 }}
            >
              Retry
            </button>
          </div>
        )}

        {previewError && (
          <div className="alert error" style={{ margin: 16, marginBottom: 0 }}>
            <div style={{ marginBottom: 8 }}>
              <strong>&#x2717; Preview Failed:</strong> {previewError}
            </div>
            <button
              className="btn small"
              onClick={handlePreview}
              disabled={loading}
              style={{ marginTop: 4 }}
            >
              Retry
            </button>
          </div>
        )}

        {preview?.validation_errors && preview.validation_errors.length > 0 && (
          <div className="alert warning" style={{ margin: 16, marginBottom: 0 }}>
            {preview.validation_errors.map((err, i) => (
              <div key={i}>{err}</div>
            ))}
          </div>
        )}

        <div style={{ flex: 1, overflow: 'auto' }}>
          {!preview ? (
            <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
              Click "Preview Config" to generate the agent configuration code.
            </div>
          ) : activeTab === 'python' ? (
            <div className="code-block" style={{ margin: 16, borderRadius: 'var(--radius-md)' }}>
              <pre style={{ color: 'var(--text-secondary)' }}>
                {preview.python_code}
              </pre>
            </div>
          ) : (
            <div className="code-block" style={{ margin: 16, borderRadius: 'var(--radius-md)' }}>
              <pre style={{ color: 'var(--text-secondary)' }}>
                {JSON.stringify(preview.json_config, null, 2)}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
