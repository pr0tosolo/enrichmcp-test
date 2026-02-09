/**
 * API client for the Agent Config UI backend.
 */

const BASE = '/api';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API error ${res.status}: ${text}`);
  }
  return res.json();
}

// ── Ontology ────────────────────────────────────────────────────────

import type {
  OntologyModule,
  TreeNode,
  ClassDetail,
  ClassSummary,
  SearchResult,
  GraphData,
  GenerateModelsResponse,
  ResolverTypeInfo,
  ResolverConfig,
  ResolverTestResult,
  TablePreview,
  AgentConfigExport,
  AgentConfigPreview,
  SavedConfig,
} from '../types';

export const ontologyApi = {
  getModules: () =>
    request<OntologyModule[]>('/ontology/modules'),

  getTree: (module: string, depth = 3) =>
    request<TreeNode>(`/ontology/tree/${module}?depth=${depth}`),

  getClass: (uri: string) =>
    request<ClassDetail>(`/ontology/class?uri=${encodeURIComponent(uri)}`),

  getHierarchy: (uri: string) =>
    request<ClassSummary[]>(`/ontology/hierarchy?uri=${encodeURIComponent(uri)}`),

  getSubclasses: (uri: string) =>
    request<ClassSummary[]>(`/ontology/subclasses?uri=${encodeURIComponent(uri)}`),

  getGraph: (uri: string, depth = 2) =>
    request<GraphData>(`/ontology/graph?uri=${encodeURIComponent(uri)}&depth=${depth}`),

  search: (query: string, limit = 50) =>
    request<SearchResult>(`/ontology/search?q=${encodeURIComponent(query)}&limit=${limit}`),

  expandSelection: (
    uris: string[],
    includeProperties: 'all' | 'required' | 'optional' = 'all'
  ) =>
    request<{
      original: string[];
      expanded: string[];
      added: Array<{
        uri: string;
        local_name: string;
        reason: string;
        relationship_type: string;
        source_class: string;
      }>;
    }>('/ontology/expand-selection', {
      method: 'POST',
      body: JSON.stringify({ uris, include_properties: includeProperties }),
    }),
};

// ── Models ──────────────────────────────────────────────────────────

export const modelsApi = {
  generate: (classUris: string[], includeAncestors = true, genRelationships = true) =>
    request<GenerateModelsResponse>('/models/generate', {
      method: 'POST',
      body: JSON.stringify({
        class_uris: classUris,
        include_ancestors: includeAncestors,
        generate_relationships: genRelationships,
      }),
    }),

  preview: (classUris: string[], includeAncestors = true) =>
    request<GenerateModelsResponse>('/models/preview', {
      method: 'POST',
      body: JSON.stringify({
        class_uris: classUris,
        include_ancestors: includeAncestors,
      }),
    }),

  relationships: (classUris: string[]) =>
    request<{ source: string; target: string; label: string; type: string }[]>(
      '/models/relationships',
      { method: 'POST', body: JSON.stringify(classUris) },
    ),
};

// ── Resolvers ───────────────────────────────────────────────────────

export const resolversApi = {
  getTypes: () =>
    request<ResolverTypeInfo[]>('/resolvers/types'),

  configure: (config: ResolverConfig) =>
    request<ResolverConfig>('/resolvers/configure', {
      method: 'POST',
      body: JSON.stringify(config),
    }),

  getConfig: (entityName: string) =>
    request<ResolverConfig>(`/resolvers/config/${entityName}`),

  getAllConfigs: () =>
    request<Record<string, ResolverConfig>>('/resolvers/configs'),

  test: (entityName: string) =>
    request<ResolverTestResult>(`/resolvers/test/${entityName}`, { method: 'POST' }),

  getDuckdbTables: () =>
    request<string[]>('/resolvers/duckdb/tables'),

  previewDuckdbTable: (tableName: string) =>
    request<TablePreview>(`/resolvers/duckdb/preview/${tableName}`),
};

// ── Config ──────────────────────────────────────────────────────────

export const configApi = {
  preview: (config: AgentConfigExport) =>
    request<AgentConfigPreview>('/config/preview', {
      method: 'POST',
      body: JSON.stringify(config),
    }),

  validate: (config: AgentConfigExport) =>
    request<{ valid: boolean; errors: string[] }>('/config/validate', {
      method: 'POST',
      body: JSON.stringify(config),
    }),

  save: (config: AgentConfigExport) =>
    request<{ id: string; name: string; json_path: string; python_path: string }>(
      '/config/save',
      { method: 'POST', body: JSON.stringify(config) },
    ),

  list: () =>
    request<SavedConfig[]>('/config/list'),
};
