// ── Ontology types ──────────────────────────────────────────────────

export interface OntologyModule {
  name: string;
  path: string;
  submodules: string[];
  class_count: number;
}

export interface TreeNode {
  id: string;
  label: string;
  type: 'module' | 'submodule' | 'file' | 'class';
  uri?: string;
  children: TreeNode[];
  has_children: boolean;
  class_count?: number;
}

export interface PropertyInfo {
  uri: string;
  local_name: string;
  range_uri: string | null;
  range_local_name: string | null;
  datatype: string | null;
  is_required: boolean;
  min_cardinality: number | null;
  max_cardinality: number | null;
  exact_cardinality: number | null;
  restriction_kind: string;
}

export interface ClassDetail {
  uri: string;
  local_name: string;
  label: string;
  definition: string;
  module: string;
  parent_uris: string[];
  parent_names: string[];
  properties: PropertyInfo[];
  disjoint_with: string[];
  named_individuals: string[];
  is_abstract: boolean;
}

export interface ClassSummary {
  uri: string;
  local_name: string;
  label: string;
  module: string;
}

export interface SearchResult {
  query: string;
  total: number;
  results: ClassSummary[];
}

// ── Graph types ─────────────────────────────────────────────────────

export interface GraphNode {
  id: string;
  label: string;
  type: string;
  uri: string;
  module: string;
  is_selected?: boolean;
  group: number;
  // D3 simulation fields
  x?: number;
  y?: number;
  fx?: number | null;
  fy?: number | null;
}

export interface GraphEdge {
  source: string | GraphNode;
  target: string | GraphNode;
  label: string;
  type: string;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

// ── Model generation types ──────────────────────────────────────────

export interface GeneratedField {
  name: string;
  python_type: string;
  is_required: boolean;
  is_relationship: boolean;
  description: string;
  target_class: string | null;
}

export interface GeneratedModel {
  class_name: string;
  uri: string;
  base_classes: string[];
  fields: GeneratedField[];
  docstring: string;
}

export interface GenerateModelsResponse {
  models: GeneratedModel[];
  relationships: GraphEdge[];
  python_code: string;
}

// ── Resolver types ──────────────────────────────────────────────────

export interface ResolverTypeInfo {
  type: string;
  label: string;
  description: string;
  config_schema: Record<string, {
    type: string;
    label: string;
    required?: boolean;
    default?: string;
  }>;
}

export interface ResolverConfig {
  entity_name: string;
  resolver_type: string;
  config: Record<string, string>;
  field_mapping: Record<string, string>;
  is_configured?: boolean;
}

export interface ResolverTestResult {
  entity_name: string;
  success: boolean;
  message: string;
  sample_data: Record<string, unknown>[];
  row_count: number;
}

export interface TablePreview {
  table_name: string;
  schema: { name: string; type: string }[];
  rows: Record<string, unknown>[];
  total_rows: number;
}

// ── Agent config types ──────────────────────────────────────────────

export interface AgentMetadata {
  name: string;
  instructions: string;
  cache_type: 'memory' | 'redis';
  cache_url?: string;
}

export interface AgentConfigExport {
  metadata: AgentMetadata;
  selected_classes: string[];
  resolver_configs: ResolverConfig[];
  ontology_source: string;
}

export interface AgentConfigPreview {
  python_code: string;
  json_config: Record<string, unknown>;
  validation_errors: string[];
}

export interface SavedConfig {
  id: string;
  name: string;
  created_at: string;
  class_count: number;
  resolver_count: number;
}

// ── Workflow step ───────────────────────────────────────────────────

export type WorkflowStep = 'explore' | 'resolvers' | 'export';
