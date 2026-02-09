import { useState, useEffect, useCallback } from 'react';
import { ontologyApi } from '../../api/client';
import { useConfigStore } from '../../stores/configStore';
import type { TreeNode, OntologyModule } from '../../types';

/* ── Single tree node row ─────────────────────────────────────────── */

function TreeNodeRow({
  node,
  depth = 0,
  onSelect,
}: {
  node: TreeNode;
  depth?: number;
  onSelect: (uri: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [children, setChildren] = useState<TreeNode[]>(node.children);
  const [loading, setLoading] = useState(false);

  const isSelected = useConfigStore((s) => s.isSelected);
  const addSelectedClass = useConfigStore((s) => s.addSelectedClass);
  const removeSelectedClass = useConfigStore((s) => s.removeSelectedClass);
  const activeClassUri = useConfigStore((s) => s.activeClassUri);

  const hasChildren = node.has_children || children.length > 0;
  const isClassNode = node.type === 'class';
  const isActive = isClassNode && activeClassUri === node.uri;
  const isChecked = isClassNode && node.uri ? isSelected(node.uri) : false;

  const handleToggle = useCallback(async () => {
    if (!hasChildren) return;

    if (!expanded && children.length === 0 && node.type !== 'class') {
      setLoading(true);
      try {
        const tree = await ontologyApi.getTree(node.id, 2);
        setChildren(tree.children || []);
      } catch {
        // If it's a module/submodule, try loading from tree endpoint
      }
      setLoading(false);
    }
    setExpanded(!expanded);
  }, [expanded, children.length, hasChildren, node]);

  const handleClick = () => {
    if (isClassNode && node.uri) {
      onSelect(node.uri);
    } else {
      handleToggle();
    }
  };

  const handleCheckbox = (e: React.ChangeEvent<HTMLInputElement>) => {
    e.stopPropagation();
    if (!node.uri) return;

    if (e.target.checked) {
      // Fetch full class detail and add
      ontologyApi.getClass(node.uri).then((cls) => {
        addSelectedClass(cls);
      });
    } else {
      removeSelectedClass(node.uri);
    }
  };

  const icon = isClassNode ? '\u25C6' : expanded ? '\u{1F4C2}' : '\u{1F4C1}';

  return (
    <div className="tree-node" style={{ paddingLeft: depth > 0 ? 0 : 0 }}>
      <div
        className={`tree-node-row ${isActive ? 'active' : ''} ${isChecked ? 'selected' : ''}`}
        onClick={handleClick}
        title={node.uri || node.label}
      >
        {hasChildren && !isClassNode ? (
          <span
            className={`tree-toggle ${expanded ? 'open' : ''}`}
            onClick={(e) => { e.stopPropagation(); handleToggle(); }}
          >
            &#x25B6;
          </span>
        ) : (
          <span className="tree-toggle" />
        )}

        <span className="tree-icon">{icon}</span>
        <span className="tree-label">{node.label}</span>

        {isClassNode && node.uri && (
          <input
            type="checkbox"
            className="tree-checkbox"
            checked={isChecked}
            onChange={handleCheckbox}
            onClick={(e) => e.stopPropagation()}
          />
        )}

        {!isClassNode && node.class_count != null && node.class_count > 0 && (
          <span className="tree-count">{node.class_count}</span>
        )}

        {loading && <span className="spinner" style={{ width: 12, height: 12 }} />}
      </div>

      {expanded && children.length > 0 && (
        <div className="tree-children">
          {children.map((child) => (
            <TreeNodeRow
              key={child.id}
              node={child}
              depth={depth + 1}
              onSelect={onSelect}
            />
          ))}
        </div>
      )}
    </div>
  );
}

/* ── Main tree component ──────────────────────────────────────────── */

export function OntologyTree({ onSelectClass }: { onSelectClass: (uri: string) => void }) {
  const [modules, setModules] = useState<OntologyModule[]>([]);
  const [trees, setTrees] = useState<Map<string, TreeNode>>(new Map());
  const [expandedModules, setExpandedModules] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<TreeNode[] | null>(null);

  // Load modules on mount
  useEffect(() => {
    ontologyApi.getModules().then((mods) => {
      setModules(mods);
      setLoading(false);
    }).catch(() => setLoading(false));
  }, []);

  // Load tree when module is expanded
  const toggleModule = async (moduleName: string) => {
    const next = new Set(expandedModules);
    if (next.has(moduleName)) {
      next.delete(moduleName);
    } else {
      next.add(moduleName);
      if (!trees.has(moduleName)) {
        const tree = await ontologyApi.getTree(moduleName, 4);
        setTrees((prev) => new Map(prev).set(moduleName, tree));
      }
    }
    setExpandedModules(next);
  };

  // Debounced search
  useEffect(() => {
    if (!searchQuery.trim()) {
      setSearchResults(null);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const result = await ontologyApi.search(searchQuery, 30);
        setSearchResults(
          result.results.map((cls) => ({
            id: cls.uri,
            label: cls.local_name,
            type: 'class' as const,
            uri: cls.uri,
            children: [],
            has_children: false,
          }))
        );
      } catch {
        setSearchResults([]);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  if (loading) {
    return (
      <div className="panel">
        <div className="loading"><span className="spinner" /> Loading ontology...</div>
      </div>
    );
  }

  return (
    <div className="panel">
      <div className="panel-header">
        <h2>Ontology Browser</h2>
      </div>
      <div style={{ padding: '8px 12px' }}>
        <input
          className="search-input"
          type="text"
          placeholder="Search classes..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
      </div>
      <div className="panel-body">
        {searchResults ? (
          // Search results mode
          searchResults.length === 0 ? (
            <div style={{ padding: 20, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
              No results found
            </div>
          ) : (
            searchResults.map((node) => (
              <TreeNodeRow
                key={node.id}
                node={node}
                onSelect={onSelectClass}
              />
            ))
          )
        ) : (
          // Tree browsing mode
          modules.map((mod) => (
            <div key={mod.name} className="tree-node">
              <div
                className="tree-node-row"
                onClick={() => toggleModule(mod.name)}
              >
                <span className={`tree-toggle ${expandedModules.has(mod.name) ? 'open' : ''}`}>
                  &#x25B6;
                </span>
                <span className="tree-icon">{'\u{1F4E6}'}</span>
                <span className="tree-label">{mod.name}</span>
                <span className="tree-count">{mod.class_count}</span>
              </div>

              {expandedModules.has(mod.name) && trees.has(mod.name) && (
                <div className="tree-children">
                  {(trees.get(mod.name)?.children || []).map((child) => (
                    <TreeNodeRow
                      key={child.id}
                      node={child}
                      depth={1}
                      onSelect={onSelectClass}
                    />
                  ))}
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
