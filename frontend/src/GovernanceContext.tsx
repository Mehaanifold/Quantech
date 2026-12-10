import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import type { PortfolioSnapshot } from './PortfolioEntry';

type Mode = 'advisory' | 'enforce';
type Profile = 'standard' | 'conservative';
type Context = {
  mode: Mode; profile: Profile; requireProduction: boolean;
  setMode: (mode: Mode) => void; setProfile: (profile: Profile) => void;
  setRequireProduction: (required: boolean) => void;
  headers: Record<string, string>; key: string;
};
const Governance = createContext<Context>({ mode: 'advisory', profile: 'standard', requireProduction: false,
  setMode: () => {}, setProfile: () => {}, setRequireProduction: () => {}, headers: {}, key: 'default' });

export function GovernanceProvider({ portfolio, children }: { portfolio?: PortfolioSnapshot; children: ReactNode }) {
  const [mode, setMode] = useState<Mode>('advisory');
  const [profile, setProfile] = useState<Profile>('standard');
  const [requireProduction, setRequireProduction] = useState(false);
  const headers = useMemo(() => ({
    'X-Quantech-Governance-Mode': mode,
    'X-Quantech-Governance-Profile': profile,
    'X-Quantech-Require-Production-Model': String(requireProduction),
    ...(portfolio ? { 'X-Quantech-Portfolio-Date': portfolio.as_of, 'X-Quantech-Portfolio-Snapshot': portfolio.snapshot_id } : {}),
  }), [mode, profile, requireProduction, portfolio]);
  const value = useMemo(() => ({ mode, profile, requireProduction, setMode, setProfile, setRequireProduction, headers,
    key: JSON.stringify([mode, profile, requireProduction, portfolio?.portfolio_id]) }), [mode, profile, requireProduction, headers, portfolio]);
  return <Governance.Provider value={value}>{children}</Governance.Provider>;
}

export const useGovernance = () => useContext(Governance);
