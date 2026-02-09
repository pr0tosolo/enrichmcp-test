import { useState } from 'react';
import { OntologyTree } from '../components/ontology/OntologyTree';
import { OntologyGraph } from '../components/ontology/OntologyGraph';
import { ClassDetail } from '../components/ontology/ClassDetail';
import { SelectionBasket } from '../components/ontology/SelectionBasket';
import { ModelPreview } from '../components/models/ModelPreview';
import { useConfigStore } from '../stores/configStore';

export function OntologyExplorer() {
  const activeClassUri = useConfigStore((s) => s.activeClassUri);
  const setActiveClassUri = useConfigStore((s) => s.setActiveClassUri);
  const generatedModels = useConfigStore((s) => s.generatedModels);

  const [centerTab, setCenterTab] = useState<'detail' | 'graph' | 'models'>('detail');

  const handleSelectClass = (uri: string) => {
    setActiveClassUri(uri);
    if (centerTab === 'models') setCenterTab('detail');
  };

  return (
    <div className="explorer-layout">
      {/* Left: Tree browser */}
      <OntologyTree onSelectClass={handleSelectClass} />

      {/* Center: Detail / Graph / Models */}
      <div style={{ display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        <div className="tabs">
          <button
            className={`tab ${centerTab === 'detail' ? 'active' : ''}`}
            onClick={() => setCenterTab('detail')}
          >
            Class Detail
          </button>
          <button
            className={`tab ${centerTab === 'graph' ? 'active' : ''}`}
            onClick={() => setCenterTab('graph')}
          >
            Relationship Graph
          </button>
          <button
            className={`tab ${centerTab === 'models' ? 'active' : ''}`}
            onClick={() => setCenterTab('models')}
            style={{
              position: 'relative',
            }}
          >
            Generated Models
            {generatedModels && (
              <span style={{
                marginLeft: 6,
                background: 'var(--accent)',
                color: 'white',
                borderRadius: 10,
                padding: '1px 6px',
                fontSize: 10,
                fontWeight: 700,
              }}>
                {generatedModels.models.length}
              </span>
            )}
          </button>
        </div>

        <div style={{ flex: 1, overflow: 'auto' }}>
          {centerTab === 'detail' && (
            <ClassDetail
              classUri={activeClassUri}
              onNavigate={handleSelectClass}
            />
          )}
          {centerTab === 'graph' && (
            <OntologyGraph
              classUri={activeClassUri}
              onNodeClick={handleSelectClass}
            />
          )}
          {centerTab === 'models' && (
            <ModelPreview />
          )}
        </div>
      </div>

      {/* Right: Selection basket */}
      <SelectionBasket />
    </div>
  );
}
