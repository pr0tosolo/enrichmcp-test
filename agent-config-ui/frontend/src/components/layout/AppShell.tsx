import { type ReactNode } from 'react';
import { WorkflowStepper } from './WorkflowStepper';
import { useConfigStore } from '../../stores/configStore';

export function AppShell({ children }: { children: ReactNode }) {
  const selectedCount = useConfigStore((s) => s.selectedClasses.size);

  return (
    <div className="app-shell">
      <header className="app-header">
        <h1>
          <span className="icon">&#x2B22;</span>
          Agent Memory Config
        </h1>
        <WorkflowStepper />
        <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
          {selectedCount > 0 && `${selectedCount} classes selected`}
        </div>
      </header>
      <main className="app-content">{children}</main>
    </div>
  );
}
