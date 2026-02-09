import { useConfigStore } from '../stores/configStore';
import { AgentConfigEditor } from '../components/config/AgentConfigEditor';

export function AgentConfig() {
  const selectedClasses = useConfigStore((s) => s.selectedClasses);
  const setStep = useConfigStore((s) => s.setStep);

  if (selectedClasses.size === 0) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%' }}>
        <div style={{ textAlign: 'center', color: 'var(--text-muted)' }}>
          <div style={{ fontSize: 48, opacity: 0.3, marginBottom: 12 }}>{'\u{1F4E4}'}</div>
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

  return <AgentConfigEditor />;
}
