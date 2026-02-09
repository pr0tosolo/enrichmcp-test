import { useConfigStore } from './stores/configStore';
import { AppShell } from './components/layout/AppShell';
import { OntologyExplorer } from './pages/OntologyExplorer';
import { ResolverSetup } from './pages/ResolverSetup';
import { AgentConfig } from './pages/AgentConfig';

export default function App() {
  const step = useConfigStore((s) => s.step);

  return (
    <AppShell>
      {step === 'explore' && <OntologyExplorer />}
      {step === 'resolvers' && <ResolverSetup />}
      {step === 'export' && <AgentConfig />}
    </AppShell>
  );
}
