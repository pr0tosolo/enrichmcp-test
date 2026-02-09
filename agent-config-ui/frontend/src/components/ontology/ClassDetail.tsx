import { useState, useEffect } from 'react';
import { ontologyApi } from '../../api/client';
import { useConfigStore } from '../../stores/configStore';
import type { ClassDetail as ClassDetailType } from '../../types';

export function ClassDetail({
  classUri,
  onNavigate,
}: {
  classUri: string | null;
  onNavigate: (uri: string) => void;
}) {
  const [cls, setCls] = useState<ClassDetailType | null>(null);
  const [loading, setLoading] = useState(false);
  const addSelectedClass = useConfigStore((s) => s.addSelectedClass);
  const removeSelectedClass = useConfigStore((s) => s.removeSelectedClass);
  const isSelected = useConfigStore((s) => s.isSelected);

  useEffect(() => {
    if (!classUri) { setCls(null); return; }
    setLoading(true);
    ontologyApi.getClass(classUri)
      .then(setCls)
      .catch(() => setCls(null))
      .finally(() => setLoading(false));
  }, [classUri]);

  if (!classUri) {
    return (
      <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
        Click a class in the tree or graph to view its details
      </div>
    );
  }

  if (loading) {
    return <div className="loading"><span className="spinner" /> Loading class...</div>;
  }

  if (!cls) {
    return <div style={{ padding: 20, color: 'var(--text-muted)' }}>Class not found</div>;
  }

  const selected = isSelected(cls.uri);

  return (
    <div className="class-detail">
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between' }}>
        <div>
          <h3>{cls.label || cls.local_name}</h3>
          <div className="uri">{cls.uri}</div>
        </div>
        <button
          className={`btn sm ${selected ? 'danger' : 'primary'}`}
          onClick={() => {
            if (selected) {
              removeSelectedClass(cls.uri);
            } else {
              addSelectedClass(cls);
            }
          }}
        >
          {selected ? '\u2715 Remove' : '\u002B Add to Selection'}
        </button>
      </div>

      {cls.module && (
        <div style={{ marginTop: 8 }}>
          <span className="badge" style={{ background: 'var(--accent-dim)', color: 'var(--accent)' }}>
            {cls.module}
          </span>
        </div>
      )}

      {cls.definition && (
        <div className="definition">{cls.definition}</div>
      )}

      {/* Parent classes */}
      {cls.parent_names.length > 0 && (
        <div className="section">
          <h4>Superclasses</h4>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {cls.parent_names.map((name, i) => (
              <button
                key={i}
                className="btn sm"
                onClick={() => onNavigate(cls.parent_uris[i])}
              >
                &#x25B2; {name}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Properties */}
      {cls.properties.length > 0 && (
        <div className="section">
          <h4>Properties ({cls.properties.length})</h4>
          <table className="props-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Type / Range</th>
                <th>Cardinality</th>
                <th>Required</th>
              </tr>
            </thead>
            <tbody>
              {cls.properties.map((prop, i) => (
                <tr key={i}>
                  <td style={{ fontFamily: 'var(--font-mono)', fontWeight: 500, color: 'var(--text-primary)' }}>
                    {prop.local_name}
                  </td>
                  <td>
                    {prop.range_local_name ? (
                      <button
                        className="btn sm"
                        style={{ padding: '2px 6px', fontSize: 11 }}
                        onClick={() => prop.range_uri && onNavigate(prop.range_uri)}
                      >
                        <span className="badge relationship">{prop.range_local_name}</span>
                      </button>
                    ) : (
                      <span style={{ color: 'var(--text-muted)' }}>
                        {prop.datatype || 'string'}
                      </span>
                    )}
                  </td>
                  <td style={{ fontFamily: 'var(--font-mono)', fontSize: 11 }}>
                    {prop.restriction_kind === 'exact'
                      ? `exactly ${prop.exact_cardinality}`
                      : prop.restriction_kind === 'min'
                        ? `min ${prop.min_cardinality}`
                        : prop.restriction_kind === 'max'
                          ? `max ${prop.max_cardinality}`
                          : prop.restriction_kind}
                  </td>
                  <td>
                    <span className={`badge ${prop.is_required ? 'required' : 'optional'}`}>
                      {prop.is_required ? 'required' : 'optional'}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Named Individuals */}
      {cls.named_individuals.length > 0 && (
        <div className="section">
          <h4>Named Individuals ({cls.named_individuals.length})</h4>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {cls.named_individuals.map((ind) => {
              const name = ind.includes('/') ? ind.split('/').pop() : ind;
              return (
                <span key={ind} className="badge" style={{ background: 'var(--bg-tertiary)', color: 'var(--text-secondary)' }}>
                  {name}
                </span>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
