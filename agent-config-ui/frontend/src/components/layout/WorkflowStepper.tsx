import { useConfigStore } from '../../stores/configStore';
import type { WorkflowStep } from '../../types';

const steps: { key: WorkflowStep; label: string; number: string }[] = [
  { key: 'explore', label: 'Explore Ontology', number: '1' },
  { key: 'resolvers', label: 'Configure Resolvers', number: '2' },
  { key: 'export', label: 'Export Config', number: '3' },
];

export function WorkflowStepper() {
  const currentStep = useConfigStore((s) => s.step);
  const setStep = useConfigStore((s) => s.setStep);

  return (
    <nav className="stepper">
      {steps.map((step, i) => (
        <div key={step.key} style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          {i > 0 && <div className="step-divider" />}
          <button
            className={`step ${currentStep === step.key ? 'active' : ''}`}
            onClick={() => setStep(step.key)}
          >
            <span className="step-number">{step.number}</span>
            {step.label}
          </button>
        </div>
      ))}
    </nav>
  );
}
