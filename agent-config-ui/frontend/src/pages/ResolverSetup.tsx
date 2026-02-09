import { useState } from 'react';
import { useConfigStore } from '../stores/configStore';
import { ResolverConfig } from '../components/resolvers/ResolverConfig';

export function ResolverSetup() {
  const selectedClasses = useConfigStore((s) => s.selectedClasses);
  const resolverConfigs = useConfigStore((s) => s.resolverConfigs);
  const setStep = useConfigStore((s) => s.setStep);
  const [activeEntity, setActiveEntity] = useState<string | null>(null);

  const classes = Array.from(selectedClasses.values());

  if (classes.length === 0) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%' }}>
        <div style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
          <div style={{ fontSize: 48, opacity: 0.3, marginBottom: 12 }}>&#x2699;</div>
          <div style={{ fontSize: 14 }}>No classes selected</div>
          <div style={{ fontSize: 12, marginTop: 4 }}>
            Go back to the Ontology Explorer to select classes first.
          </div>
          <button className="btn" style={{ marginTop: 16 }} onClick={() => setStep('explore')}>
            &#x2190; Back to Explorer
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="resolver-layout">
      {/* Left: Entity list */}
      <div className="panel">
        <div className="panel-header">
          <h2>Entities ({classes.length})</h2>
        </div>
        <div className="panel-body">
          {classes.map((cls) => {
            const isConfigured = resolverConfigs.has(cls.local_name);
            return (
              <div
                key={cls.uri}
                className={`entity-list-item ${activeEntity === cls.local_name ? 'active' : ''}`}
                onClick={() => setActiveEntity(cls.local_name)}
              >
                <span className={`dot ${isConfigured ? 'configured' : ''}`} />
                <span style={{ flex: 1, fontWeight: 500 }}>{cls.local_name}</span>
                {isConfigured && (
                  <span style={{ fontSize: 10, color: 'var(--success)' }}>&#x2713;</span>
                )}
              </div>
            );
          })}
        </div>
        <div className="panel-footer">
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 8 }}>
            {resolverConfigs.size} of {classes.length} configured
          </div>
          <button
            className="btn primary"
            style={{ width: '100%', justifyContent: 'center' }}
            onClick={() => setStep('export')}
          >
            Export Config &#x2192;
          </button>
        </div>
      </div>

      {/* Right: Config form */}
      <div style={{ overflow: 'auto' }}>
        <ResolverConfig entityName={activeEntity} />
      </div>
    </div>
  );
}
