import { useState } from 'react';
import { useConfigStore } from '../../stores/configStore';
import { modelsApi, ontologyApi } from '../../api/client';

export function SelectionBasket() {
  const selectedClasses = useConfigStore((s) => s.selectedClasses);
  const autoAddedClasses = useConfigStore((s) => s.autoAddedClasses);
  const removeSelectedClass = useConfigStore((s) => s.removeSelectedClass);
  const clearSelection = useConfigStore((s) => s.clearSelection);
  const setStep = useConfigStore((s) => s.setStep);
  const setGeneratedModels = useConfigStore((s) => s.setGeneratedModels);
  const setActiveClassUri = useConfigStore((s) => s.setActiveClassUri);
  const [generating, setGenerating] = useState(false);
  const [expanding, setExpanding] = useState(false);
  const [expansionMode, setExpansionMode] = useState<'all' | 'required' | 'optional'>('all');

  const classes = Array.from(selectedClasses.values());

  const handleGenerate = async () => {
    if (classes.length === 0) return;
    setGenerating(true);
    try {
      const uris = classes.map((c) => c.uri);
      const result = await modelsApi.generate(uris);
      setGeneratedModels(result);
    } catch (err) {
      console.error('Model generation failed:', err);
    }
    setGenerating(false);
  };

  const handleExpandSelection = async () => {
    if (classes.length === 0) return;
    setExpanding(true);
    try {
      const currentUris = classes.map((c) => c.uri);
      const expansion = await ontologyApi.expandSelection(currentUris, expansionMode);

      if (expansion.added.length > 0) {
        // Fetch full details for each added class
        for (const added of expansion.added) {
          try {
            const detail = await ontologyApi.getClass(added.uri);

            // Add to selection with auto-added metadata
            const store = useConfigStore.getState();
            const nextSelected = new Map(store.selectedClasses);
            const nextAutoAdded = new Map(store.autoAddedClasses);

            if (!nextSelected.has(detail.uri)) {
              nextSelected.set(detail.uri, detail);
              nextAutoAdded.set(detail.uri, {
                reason: added.reason,
                sourceClass: added.source_class,
              });
            }

            // Update store
            useConfigStore.setState({
              selectedClasses: nextSelected,
              autoAddedClasses: nextAutoAdded,
            });
          } catch (err) {
            console.error(`Failed to fetch details for ${added.uri}:`, err);
          }
        }

        alert(`Added ${expansion.added.length} related classes to selection`);
      } else {
        alert('No additional related classes found');
      }
    } catch (err) {
      console.error('Expand selection failed:', err);
      alert('Failed to expand selection: ' + (err as any).message);
    }
    setExpanding(false);
  };

  return (
    <div className="panel">
      <div className="panel-header">
        <h2>Selection ({classes.length})</h2>
        {classes.length > 0 && (
          <button className="btn sm danger" onClick={clearSelection}>
            Clear
          </button>
        )}
      </div>

      <div className="panel-body">
        {classes.length === 0 ? (
          <div className="basket-empty">
            <div className="icon">&#x2B22;</div>
            <div>No classes selected</div>
            <div style={{ marginTop: 4, fontSize: 11, color: 'var(--text-muted)' }}>
              Click the checkbox next to a class in the tree,<br />
              or double-click a node in the graph to add it.
            </div>
          </div>
        ) : (
          classes.map((cls) => {
            const autoAddedInfo = autoAddedClasses.get(cls.uri);
            const isAutoAdded = !!autoAddedInfo;

            return (
              <div
                key={cls.uri}
                className="basket-item"
                onClick={() => setActiveClassUri(cls.uri)}
                style={{ cursor: 'pointer' }}
                title={isAutoAdded ? `Auto-added: ${autoAddedInfo.reason}` : undefined}
              >
                <div style={{ flex: 1 }}>
                  <div className="name">
                    {cls.local_name}
                    {isAutoAdded && (
                      <span
                        style={{
                          marginLeft: 6,
                          fontSize: 10,
                          padding: '2px 6px',
                          borderRadius: 3,
                          background: 'var(--bg-secondary)',
                          color: 'var(--text-muted)',
                          fontWeight: 500,
                        }}
                      >
                        AUTO
                      </span>
                    )}
                  </div>
                  <div className="module">
                    {cls.module}
                    {isAutoAdded && (
                      <span style={{ fontSize: 10, color: 'var(--text-muted)', marginLeft: 4 }}>
                        &#x2022; via {autoAddedInfo.sourceClass}
                      </span>
                    )}
                  </div>
                </div>
                <button
                  className="remove"
                  onClick={(e) => {
                    e.stopPropagation();
                    removeSelectedClass(cls.uri);
                  }}
                >
                  &#x2715;
                </button>
              </div>
            );
          })
        )}
      </div>

      {classes.length > 0 && (
        <div className="panel-footer" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ padding: '8px 0', fontSize: 11, borderBottom: '1px solid var(--border)' }}>
            <div style={{ marginBottom: 6, fontWeight: 500, color: 'var(--text-primary)' }}>
              Include in expansion:
            </div>
            <label style={{ display: 'block', marginBottom: 4, cursor: 'pointer' }}>
              <input
                type="radio"
                value="all"
                checked={expansionMode === 'all'}
                onChange={(e) => setExpansionMode(e.target.value as 'all')}
                disabled={expanding || generating}
                style={{ marginRight: 6 }}
              />
              <span>All properties (required + related)</span>
            </label>
            <label style={{ display: 'block', marginBottom: 4, cursor: 'pointer' }}>
              <input
                type="radio"
                value="required"
                checked={expansionMode === 'required'}
                onChange={(e) => setExpansionMode(e.target.value as 'required')}
                disabled={expanding || generating}
                style={{ marginRight: 6 }}
              />
              <span>Required properties only</span>
            </label>
            <label style={{ display: 'block', cursor: 'pointer' }}>
              <input
                type="radio"
                value="optional"
                checked={expansionMode === 'optional'}
                onChange={(e) => setExpansionMode(e.target.value as 'optional')}
                disabled={expanding || generating}
                style={{ marginRight: 6 }}
              />
              <span>Related (optional) properties only</span>
            </label>
          </div>
          <button
            className="btn secondary"
            style={{ width: '100%', justifyContent: 'center' }}
            onClick={handleExpandSelection}
            disabled={expanding || generating}
            title="Auto-add related classes based on selected mode"
          >
            {expanding ? (
              <><span className="spinner" /> Expanding...</>
            ) : (
              <>&#x2728; Expand Selection</>
            )}
          </button>
          <button
            className="btn primary"
            style={{ width: '100%', justifyContent: 'center' }}
            onClick={handleGenerate}
            disabled={generating}
          >
            {generating ? (
              <><span className="spinner" /> Generating...</>
            ) : (
              <>&lt;/&gt; Generate Models</>
            )}
          </button>
          <button
            className="btn"
            style={{ width: '100%', justifyContent: 'center' }}
            onClick={() => setStep('resolvers')}
          >
            Configure Resolvers &#x2192;
          </button>
        </div>
      )}
    </div>
  );
}
