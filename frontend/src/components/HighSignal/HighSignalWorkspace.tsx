import React, { useState, useEffect, useCallback } from 'react';
import {
  Target,
  Sparkles,
  FolderGit2,
  Send,
  BarChart3,
  ShieldCheck,
  ShieldAlert,
  RefreshCw,
} from 'lucide-react';
import {
  HighSignalAnalytics,
  HighSignalConfig,
  HighSignalCopilotSummary,
  HighSignalTarget,
  HighSignalTargetStatus,
  Job,
  OutreachChannel,
  OutreachRole,
  OutreachTouchpoint,
  PacingStatus,
  PortfolioProject,
} from '../../types';
import { api } from '../../api/client';
import { FocusQueuePanel } from './FocusQueuePanel';
import { AirtightBuildsPanel } from './AirtightBuildsPanel';
import { WarmOutreachPanel } from './WarmOutreachPanel';
import { SignalAnalyticsPanel } from './SignalAnalyticsPanel';
import { ScamShieldPanel } from './ScamShieldPanel';

type SubTab = 'focus' | 'builds' | 'outreach' | 'analytics' | 'shield';

interface HighSignalWorkspaceProps {
  onJobPromoted: (job: Job) => void;
}

export const HighSignalWorkspace: React.FC<HighSignalWorkspaceProps> = ({ onJobPromoted }) => {
  const [subTab, setSubTab] = useState<SubTab>('focus');
  const [loading, setLoading] = useState(true);
  const [runningCopilot, setRunningCopilot] = useState(false);

  const [config, setConfig] = useState<HighSignalConfig | null>(null);
  const [pacing, setPacing] = useState<PacingStatus | null>(null);
  const [projects, setProjects] = useState<PortfolioProject[]>([]);
  const [targets, setTargets] = useState<HighSignalTarget[]>([]);
  const [touchpoints, setTouchpoints] = useState<OutreachTouchpoint[]>([]);
  const [analytics, setAnalytics] = useState<HighSignalAnalytics | null>(null);
  const [lastRunBanner, setLastRunBanner] = useState<HighSignalCopilotSummary | null>(null);
  const [outreachFilterTargetId, setOutreachFilterTargetId] = useState<number | null>(null);

  const refreshAll = useCallback(async (silent: boolean = false) => {
    if (!silent) setLoading(true);
    try {
      const [cfg, pac, projs, targs, outs, an] = await Promise.all([
        api.highSignal.getConfig(),
        api.highSignal.getPacing(),
        api.highSignal.getProjects(),
        api.highSignal.getTargets(),
        api.highSignal.getOutreach(),
        api.highSignal.getAnalytics(),
      ]);
      setConfig(cfg);
      setPacing(pac);
      setProjects(projs);
      setTargets(targs);
      setTouchpoints(outs);
      setAnalytics(an);
    } catch (err) {
      console.error('Failed to load High-Signal workspace:', err);
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const handleRunCopilot = async () => {
    setRunningCopilot(true);
    try {
      const summary = await api.highSignal.runCopilot({ force_refresh: false });
      setLastRunBanner(summary);
      await refreshAll(true);
      setSubTab('focus');
    } finally {
      setRunningCopilot(false);
    }
  };

  const dailyPct = pacing
    ? Math.min(100, Math.round((pacing.daily_used / Math.max(1, pacing.daily_cap)) * 100))
    : 0;
  const weeklyPct = pacing
    ? Math.min(100, Math.round((pacing.weekly_used / Math.max(1, pacing.weekly_cap)) * 100))
    : 0;

  if (loading) {
    return (
      <div className="py-20 text-center text-slate-400 text-sm">
        Loading High-Signal Traction workspace...
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      {/* Header & Quality-First Copilot CTA */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 bg-slate-800/70 border border-teal-500/30 rounded-2xl p-5">
        <div className="space-y-1">
          <div className="flex items-center space-x-2">
            <Target className="w-6 h-6 text-teal-400" />
            <h1 className="text-xl font-extrabold text-white tracking-tight">
              High-Signal Traction Mode
            </h1>
            <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-teal-500/15 text-teal-300 border border-teal-500/30">
              Isolated Workspace
            </span>
          </div>
          <p className="text-xs text-slate-400 max-w-2xl">
            Shift from high-volume clicking to targeted SWE &amp; hybrid roles—enforcing daily/weekly application caps, leading with your Airtight Builds, and pairing every application with warm outreach. Your existing JobPulse Pipeline &amp; Autopilot remain untouched.
          </p>
        </div>

        <div className="flex items-center space-x-2.5 shrink-0">
          <button
            onClick={() => refreshAll(true)}
            className="p-2 rounded-xl bg-slate-900 hover:bg-slate-700 text-slate-300 border border-slate-700 transition"
            title="Refresh High-Signal data"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
          <button
            onClick={handleRunCopilot}
            disabled={runningCopilot}
            className="flex items-center space-x-2 px-4 py-2.5 rounded-xl text-xs font-bold bg-gradient-to-r from-teal-600 to-emerald-600 hover:from-teal-500 hover:to-emerald-500 disabled:opacity-60 text-white shadow-md transition"
          >
            <Sparkles className="w-4 h-4" />
            <span>{runningCopilot ? 'Scouting Fresh Tier 1/2 Roles...' : 'Run Quality-First Copilot'}</span>
          </button>
        </div>
      </div>

      {/* Pacing & Anti-Burnout Cap Strip */}
      {pacing && (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-4 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-400 font-medium">Daily App Cap</span>
              <span className={`font-bold ${pacing.is_daily_capped ? 'text-amber-400' : 'text-teal-300'}`}>
                {pacing.daily_used} / {pacing.daily_cap}
              </span>
            </div>
            <div className="w-full h-2 bg-slate-900 rounded-full overflow-hidden">
              <div
                className={`h-2 rounded-full transition-all ${
                  pacing.is_daily_capped ? 'bg-amber-500' : 'bg-teal-500'
                }`}
                style={{ width: `${dailyPct}%` }}
              />
            </div>
          </div>

          <div className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-4 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-400 font-medium">Weekly App Cap</span>
              <span className={`font-bold ${pacing.is_weekly_capped ? 'text-amber-400' : 'text-emerald-300'}`}>
                {pacing.weekly_used} / {pacing.weekly_cap}
              </span>
            </div>
            <div className="w-full h-2 bg-slate-900 rounded-full overflow-hidden">
              <div
                className={`h-2 rounded-full transition-all ${
                  pacing.is_weekly_capped ? 'bg-amber-500' : 'bg-emerald-500'
                }`}
                style={{ width: `${weeklyPct}%` }}
              />
            </div>
          </div>

          <div className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-4 flex items-center justify-between">
            <div>
              <div className="text-xs text-slate-400">Warm Outreach Sent</div>
              <div className="text-xl font-black text-cyan-300 mt-0.5">{pacing.outreach_sent}</div>
            </div>
            <div className="text-right text-[11px] text-slate-400">
              <div>{pacing.outreach_drafts} drafts ready</div>
              <div className={pacing.follow_ups_due > 0 ? 'text-amber-300 font-semibold' : ''}>
                {pacing.follow_ups_due} follow-ups due
              </div>
            </div>
          </div>

          <div className="bg-slate-800/70 border border-slate-700/60 rounded-2xl p-4 flex items-center justify-between">
            <div>
              <div className="text-xs text-slate-400">Airtight Builds</div>
              <div className="text-xl font-black text-emerald-300 mt-0.5">
                {projects.filter((p) => p.is_featured).length}
              </div>
            </div>
            <ShieldCheck className="w-7 h-7 text-emerald-500/60" />
          </div>
        </div>
      )}

      {/* Copilot Run Feedback Banner */}
      {lastRunBanner && (
        <div
          className={`rounded-xl p-3.5 text-xs flex flex-wrap items-center justify-between gap-2 border ${
            lastRunBanner.capped
              ? 'bg-amber-500/10 border-amber-500/30 text-amber-200'
              : 'bg-teal-500/10 border-teal-500/30 text-teal-100'
          }`}
        >
          <span>
            <strong>Quality-First Copilot:</strong> {lastRunBanner.message} (Scanned {lastRunBanner.scanned_count}, skipped {lastRunBanner.filtered_stale_or_repost} stale/reposts, {lastRunBanner.filtered_tier_mismatch} tier mismatches)
          </span>
          <button
            onClick={() => setLastRunBanner(null)}
            className="text-slate-300 hover:text-white font-semibold"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Sub-navigation */}
      <div className="flex flex-wrap gap-1.5 bg-slate-900/70 p-1.5 rounded-xl border border-slate-800 w-fit">
        {[
          { id: 'focus', label: `Focus Queue (${targets.filter((t) => t.status !== 'archived').length})`, icon: Target },
          { id: 'builds', label: `Airtight Builds (${projects.length})`, icon: FolderGit2 },
          { id: 'outreach', label: `Warm Outreach (${touchpoints.length})`, icon: Send },
          { id: 'analytics', label: 'Signal Analytics & Caps', icon: BarChart3 },
          { id: 'shield', label: 'Scam Shield', icon: ShieldAlert },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              onClick={() => setSubTab(item.id as SubTab)}
              className={`flex items-center space-x-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition ${
                subTab === item.id
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:text-white hover:bg-slate-800'
              }`}
            >
              <Icon className="w-4 h-4" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>

      {/* Sub-view content */}
      {subTab === 'focus' && (
        <FocusQueuePanel
          targets={targets}
          projects={projects}
          pacing={pacing}
          onAddTarget={async (payload) => {
            await api.highSignal.createTarget(payload);
            await refreshAll(true);
          }}
          onUpdateStatus={async (id: number, status: HighSignalTargetStatus, forceOverCap = false) => {
            await api.highSignal.updateTarget(id, { status, force_over_cap: forceOverCap });
            await refreshAll(true);
          }}
          onDeleteTarget={async (id: number) => {
            await api.highSignal.deleteTarget(id);
            await refreshAll(true);
          }}
          onRegenerateMaterials={async (id: number) => {
            await api.highSignal.regenerateMaterials(id);
            await refreshAll(true);
          }}
          onPromoteTarget={async (id: number) => {
            const res = await api.highSignal.promoteTarget(id);
            if (res.promoted && res.job) {
              onJobPromoted(res.job);
            }
            await refreshAll(true);
          }}
          onOpenOutreachForTarget={(targetId: number) => {
            setOutreachFilterTargetId(targetId);
            setSubTab('outreach');
          }}
        />
      )}

      {subTab === 'builds' && (
        <AirtightBuildsPanel
          projects={projects}
          onCreateProject={async (payload) => {
            await api.highSignal.createProject(payload);
            await refreshAll(true);
          }}
          onUpdateProject={async (id, payload) => {
            await api.highSignal.updateProject(id, payload);
            await refreshAll(true);
          }}
          onDeleteProject={async (id) => {
            await api.highSignal.deleteProject(id);
            await refreshAll(true);
          }}
          onSeedStarters={async () => {
            await api.highSignal.seedStarterProjects();
            await refreshAll(true);
          }}
        />
      )}

      {subTab === 'outreach' && (
        <WarmOutreachPanel
          touchpoints={touchpoints}
          targets={targets}
          selectedTargetId={outreachFilterTargetId}
          onClearSelectedTarget={() => setOutreachFilterTargetId(null)}
          onCreateTouchpoint={async (payload: {
            target_id: number;
            contact_name: string;
            contact_role: OutreachRole;
            contact_url: string;
            channel: OutreachChannel;
            message_draft?: string;
          }) => {
            await api.highSignal.createOutreach(payload);
            await refreshAll(true);
          }}
          onUpdateTouchpoint={async (id, payload) => {
            await api.highSignal.updateOutreach(id, payload);
            await refreshAll(true);
          }}
          onDeleteTouchpoint={async (id) => {
            await api.highSignal.deleteOutreach(id);
            await refreshAll(true);
          }}
          onGenerateDraft={async (targetId, role, contactName) => {
            const res = await api.highSignal.generateOutreachDraft({
              target_id: targetId,
              contact_role: role,
              contact_name: contactName,
            });
            return res.draft;
          }}
        />
      )}

      {subTab === 'analytics' && (
        <SignalAnalyticsPanel
          analytics={analytics}
          config={config}
          onSaveConfig={async (updates) => {
            await api.highSignal.updateConfig(updates);
            await refreshAll(true);
          }}
        />
      )}

      {subTab === 'shield' && <ScamShieldPanel />}
    </div>
  );
};
