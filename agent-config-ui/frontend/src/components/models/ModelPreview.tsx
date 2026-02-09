import { useConfigStore } from '../../stores/configStore';

export function ModelPreview() {
  const generatedModels = useConfigStore((s) => s.generatedModels);

  if (!generatedModels) {
    return (
      <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)' }}>
        <p>Generate models from your selected classes to see the code preview.</p>
      </div>
    );
  }

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
      {/* Model summary */}
      <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--border)', flexShrink: 0 }}>
        <div style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
          Generated <strong>{generatedModels.models.length}</strong> models
          {generatedModels.relationships.length > 0 && (
            <span> with <strong>{generatedModels.relationships.length}</strong> relationships</span>
          )}
        </div>
      </div>

      {/* Model cards */}
      <div style={{ flex: 1, overflow: 'auto', padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
        {generatedModels.models.map((model) => (
          <div
            key={model.class_name}
            style={{
              background: 'var(--bg-tertiary)',
              borderRadius: 'var(--radius-md)',
              border: '1px solid var(--border)',
              padding: 16,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <span style={{ fontWeight: 600, fontSize: 14, color: 'var(--accent)' }}>
                {model.class_name}
              </span>
              {model.base_classes.length > 0 && (
                <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                  extends {model.base_classes.join(', ')}
                </span>
              )}
            </div>

            {model.docstring && (
              <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 8 }}>
                {model.docstring.length > 120
                  ? model.docstring.slice(0, 120) + '...'
                  : model.docstring}
              </div>
            )}

            {model.fields.length > 0 && (
              <table className="props-table" style={{ fontSize: 11 }}>
                <thead>
                  <tr>
                    <th>Field</th>
                    <th>Type</th>
                    <th>Kind</th>
                  </tr>
                </thead>
                <tbody>
                  {model.fields.map((f) => (
                    <tr key={f.name}>
                      <td style={{ fontFamily: 'var(--font-mono)', color: 'var(--text-primary)' }}>
                        {f.name}
                      </td>
                      <td style={{ fontFamily: 'var(--font-mono)' }}>{f.python_type}</td>
                      <td>
                        {f.is_relationship ? (
                          <span className="badge relationship">rel</span>
                        ) : f.is_required ? (
                          <span className="badge required">req</span>
                        ) : (
                          <span className="badge optional">opt</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        ))}
      </div>

      {/* Python code */}
      {generatedModels.python_code && (
        <div style={{ borderTop: '1px solid var(--border)', maxHeight: '40%', overflow: 'auto' }}>
          <div style={{
            padding: '8px 16px',
            fontSize: 12,
            fontWeight: 600,
            color: 'var(--text-muted)',
            textTransform: 'uppercase',
            letterSpacing: '0.05em',
          }}>
            Generated Python Code
          </div>
          <div className="code-block" style={{ margin: '0 16px 16px', borderRadius: 'var(--radius-md)' }}>
            <pre style={{ color: 'var(--text-secondary)' }}>
              {generatedModels.python_code}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
