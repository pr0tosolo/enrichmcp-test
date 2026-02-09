/**
 * Zustand store for agent configuration state.
 *
 * Manages: selected ontology classes, resolver configs, agent metadata,
 * and the active workflow step.
 */

import { create } from 'zustand';
import type {
  ClassDetail,
  ResolverConfig,
  AgentMetadata,
  WorkflowStep,
  GenerateModelsResponse,
} from '../types';
import { ontologyApi } from '../api/client';

interface ConfigState {
  // ── Workflow ──
  step: WorkflowStep;
  setStep: (step: WorkflowStep) => void;

  // ── Ontology selection ──
  selectedClasses: Map<string, ClassDetail>;  // uri -> ClassDetail
  autoAddedClasses: Map<string, { reason: string; sourceClass: string }>;  // uri -> metadata
  addSelectedClass: (cls: ClassDetail) => Promise<void>;
  removeSelectedClass: (uri: string) => void;
  clearSelection: () => void;
  isSelected: (uri: string) => boolean;
  isAutoAdded: (uri: string) => boolean;

  // ── Generated models ──
  generatedModels: GenerateModelsResponse | null;
  setGeneratedModels: (models: GenerateModelsResponse | null) => void;

  // ── Resolver configs ──
  resolverConfigs: Map<string, ResolverConfig>;
  setResolverConfig: (entityName: string, config: ResolverConfig) => void;
  removeResolverConfig: (entityName: string) => void;

  // ── Agent metadata ──
  agentMetadata: AgentMetadata;
  setAgentMetadata: (meta: Partial<AgentMetadata>) => void;

  // ── Active class for detail view ──
  activeClassUri: string | null;
  setActiveClassUri: (uri: string | null) => void;
}

export const useConfigStore = create<ConfigState>((set, get) => ({
  // ── Workflow ──
  step: 'explore',
  setStep: (step) => set({ step }),

  // ── Ontology selection ──
  selectedClasses: new Map(),
  autoAddedClasses: new Map(),
  addSelectedClass: async (cls) => {
    // Add the class to selection (auto-expansion now done via manual button)
    set((state) => {
      const next = new Map(state.selectedClasses);
      next.set(cls.uri, cls);
      return { selectedClasses: next };
    });
  },
  removeSelectedClass: (uri) =>
    set((state) => {
      const next = new Map(state.selectedClasses);
      const nextAutoAdded = new Map(state.autoAddedClasses);
      next.delete(uri);
      nextAutoAdded.delete(uri);
      return { selectedClasses: next, autoAddedClasses: nextAutoAdded };
    }),
  clearSelection: () => set({ selectedClasses: new Map(), autoAddedClasses: new Map() }),
  isSelected: (uri) => get().selectedClasses.has(uri),
  isAutoAdded: (uri) => get().autoAddedClasses.has(uri),

  // ── Generated models ──
  generatedModels: null,
  setGeneratedModels: (models) => set({ generatedModels: models }),

  // ── Resolver configs ──
  resolverConfigs: new Map(),
  setResolverConfig: (entityName, config) =>
    set((state) => {
      const next = new Map(state.resolverConfigs);
      next.set(entityName, config);
      return { resolverConfigs: next };
    }),
  removeResolverConfig: (entityName) =>
    set((state) => {
      const next = new Map(state.resolverConfigs);
      next.delete(entityName);
      return { resolverConfigs: next };
    }),

  // ── Agent metadata ──
  agentMetadata: {
    name: 'FIBO Domain Agent',
    instructions: '',
    cache_type: 'memory',
  },
  setAgentMetadata: (meta) =>
    set((state) => ({
      agentMetadata: { ...state.agentMetadata, ...meta },
    })),

  // ── Active class ──
  activeClassUri: null,
  setActiveClassUri: (uri) => set({ activeClassUri: uri }),
}));
