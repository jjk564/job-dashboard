import React, { useState } from 'react';
import {
  Sparkles,
  ExternalLink,
  Copy,
  Check,
  RefreshCw,
  ArrowUpRight,
  Trash2,
  Plus,
  Clock,
  AlertTriangle,
  FileText,
  Mail,
  Send,
} from 'lucide-react';
import {
  HighSignalTarget,
  PortfolioProject,
  PacingStatus,
  HighSignalTargetStatus,
} from '../../types';

interface FocusQueuePanelProps {
  targets: HighSignalTarget[];
  projects: PortfolioProject[];
  pacing: PacingStatus | null;
  onAddTarget: (payload: {
    title: string;
    company: string;
    location: string;
    url: string;
    description: string;
    posted_at?: string;
  }) => Promise<void>;
  onUpdateStatus: (id: number, status: HighSignalTargetStatus, forceOverCap?: boolean) => Promise<void>;
  onDeleteTarget: (id: number) => Promise<void>;
  onRegenerateMaterials: (id: number) => Promise<void>;
  onPromoteTarget: (id: number) => Promise<void>;
  onOpenOutreachForTarget: (targetId: number) => void;
}

const TIER_BADGES: Record<string, { label: string; cls: string }> = {
  tier_1_swe: {
    label: 'Tier 1 • Core SWE / Backend / Data',
    cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  },
  tier_2_hybrid: {
    label: 'Tier 2 • Hybrid Tech / Systems',
    cls: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30',
  },
  tier_3_broad: {
    label: 'Tier 3 • Broad',
    cls: 'bg-slate-700/60 text-slate-300 border-slate-600',
  },
};

export const FocusQueuePanel: React.FC<FocusQueuePanelProps> = ({
  targets,
  projects,
  pacing,
  onAddTarget,
  onUpdateStatus,
  onDeleteTarget,
  onRegenerateMaterials,
  onPromoteTarget,
  onOpenOutreachForTarget,
}) => {
  const [filterStatus, setFilterStatus] = useState<string>('active');
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [docTab, setDocTab] = useState<'resume' | 'cover'>('resume');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [showAddForm, setShowAddForm] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [formTitle, setFormTitle] = useState('');
  const [formCompany, setFormCompany] = useState('');
  const [formLocation, setFormLocation] = useState('Remote');
  const [formUrl, setFormUrl] = useState('');
  const [formPostedAt, setFormPostedAt] = useState('today');
  const [formDesc, setFormDesc] = useState('');

  const projectMap = new Map(projects.map((p) => [p.id, p]));

  const filteredTargets = targets.filter((t) => {
    if (filterStatus === 'active') return t.status !== 'archived';
    if (filterStatus === 'all') return true;
    return t.status === filterStatus;
  });

  const handleCopy = async (text: string, key: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // Ignore clipboard failures
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formTitle.trim() || !formCompany.trim()) return;
    setErrorMsg(null);
    try {
      await onAddTarget({
        title: formTitle.trim(),
        company: formCompany.trim(),
        location: formLocation.trim() || 'Remote',
        url: formUrl.trim(),
        description: formDesc.trim(),
        posted_at: formPostedAt.trim() || undefined,
      });
      setFormTitle('');
      setFormCompany('');
      setFormUrl('');
      setFormDesc('');
      setShowAddForm(false);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to add target');
    }
  };

  const handleStatusChange = async (target: HighSignalTarget, nextStatus: HighSignalTargetStatus) => {
    setBusyId(target.id);
    setErrorMsg(null);
    try {
      await onUpdateStatus(target.id, nextStatus, false);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Status update failed';
      setErrorMsg(msg);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-4">
      {/* Filter & Manual Add Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-800/60 border border-slate-700/60 rounded-2xl p-4">
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { id: 'active', label: 'Active Focus' },
            { id: 'queued', label: 'Queued' },
            { id: 'applied', label: 'Applied' },
            { id: 'outreach_sent', label: 'Warm Outreach Sent' },
            { id: 'interviewing', label: 'Interviewing' },
            { id: 'archived', label: 'Archived' },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setFilterStatus(tab.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                filterStatus === tab.id
                  ? 'bg-teal-600 text-white'
                  : 'bg-slate-900/70 text-slate-300 hover:bg-slate-700/70'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <button
          onClick={() => setShowAddForm((prev) => !prev)}
          className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-slate-700 hover:bg-slate-600 text-white transition"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Add Target Manually</span>
        </button>
      </div>

      {errorMsg && (
        <div className="bg-amber-500/10 border border-amber-500/30 text-amber-200 rounded-xl p-3 text-xs flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button onClick={() => setErrorMsg(null)} className="text-amber-300 hover:text-white font-semibold">
            Dismiss
          </button>
        </div>
      )}

      {showAddForm && (
        <form
          onSubmit={handleCreate}
          className="bg-slate-800/80 border border-slate-700 rounded-2xl p-4 space-y-3"
        >
          <div className="text-xs font-bold uppercase tracking-wider text-teal-300">
            Add High-Signal Target Role
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <input
              type="text"
              required
              placeholder="Role Title (e.g. Backend Software Engineer)"
              value={formTitle}
              onChange={(e) => setFormTitle(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
            <input
              type="text"
              required
              placeholder="Company"
              value={formCompany}
              onChange={(e) => setFormCompany(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
            <input
              type="text"
              placeholder="Location (e.g. Remote, US)"
              value={formLocation}
              onChange={(e) => setFormLocation(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
            <input
              type="text"
              placeholder="Posted (e.g. today, 2 days ago, YYYY-MM-DD)"
              value={formPostedAt}
              onChange={(e) => setFormPostedAt(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
          </div>
          <input
            type="url"
            placeholder="Job Posting URL (optional)"
            value={formUrl}
            onChange={(e) => setFormUrl(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
          />
          <textarea
            rows={3}
            placeholder="Paste key job description requirements so SWE framing matches your Airtight Builds..."
            value={formDesc}
            onChange={(e) => setFormDesc(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
          />
          <div className="flex justify-end space-x-2">
            <button
              type="button"
              onClick={() => setShowAddForm(false)}
              className="px-3 py-1.5 rounded-lg text-xs text-slate-300 hover:bg-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-1.5 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-500 text-white"
            >
              Score & Add to Focus Queue
            </button>
          </div>
        </form>
      )}

      {/* Target Cards */}
      {filteredTargets.length === 0 ? (
        <div className="bg-slate-800/50 border border-slate-700/60 rounded-2xl p-10 text-center space-y-2">
          <Sparkles className="w-7 h-7 text-teal-400 mx-auto" />
          <p className="text-sm font-semibold text-slate-200">No High-Signal targets in this view yet</p>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            Click <strong>Run Quality-First Copilot</strong> above to scout fresh Tier 1 &amp; Tier 2 roles up to your daily cap, or add a specific target role manually.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {filteredTargets.map((target) => {
            const tierMeta = TIER_BADGES[target.target_tier] || TIER_BADGES.tier_3_broad;
            const isExpanded = expandedId === target.id;
            const isBusy = busyId === target.id;
            const matchedProjects = target.matched_project_ids
              .map((pid) => projectMap.get(pid))
              .filter((p): p is PortfolioProject => Boolean(p));

            return (
              <div
                key={target.id}
                className="bg-slate-800/70 border border-slate-700/70 rounded-2xl p-5 space-y-4 shadow-sm"
              >
                <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${tierMeta.cls}`}>
                        {tierMeta.label}
                      </span>
                      <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-teal-500/20 text-teal-200 border border-teal-500/30">
                        Signal {target.signal_score}%
                      </span>
                      <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-900 text-slate-300 border border-slate-700">
                        Fit {target.fit_score}%
                      </span>
                      <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-900 text-slate-300 border border-slate-700 flex items-center space-x-1">
                        <Clock className="w-3 h-3 text-emerald-400" />
                        <span>
                          {target.age_days !== null && target.age_days !== undefined
                            ? `${target.age_days}d old`
                            : `Freshness ${target.freshness_score}%`}
                        </span>
                      </span>
                      {target.is_repost_suspect && (
                        <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                          Repost Suspect
                        </span>
                      )}
                    </div>

                    <div>
                      <h3 className="text-base font-bold text-white flex items-center space-x-2">
                        <span>{target.title}</span>
                        {target.url && (
                          <a
                            href={target.url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-teal-400 hover:text-teal-300"
                            title="Open posting"
                          >
                            <ExternalLink className="w-4 h-4" />
                          </a>
                        )}
                      </h3>
                      <p className="text-xs text-slate-400">
                        {target.company} • {target.location} ({target.workplace_type}) • Source: {target.source}
                      </p>
                    </div>

                    {/* Matched Airtight Builds */}
                    {matchedProjects.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 pt-1">
                        <span className="text-[11px] text-slate-400 font-medium">Airtight Proof:</span>
                        {matchedProjects.map((proj) => (
                          <span
                            key={proj.id}
                            className="text-[11px] px-2 py-0.5 rounded-md bg-emerald-500/10 text-emerald-300 border border-emerald-500/25 font-medium"
                          >
                            {proj.name}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Status & Quick Actions */}
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <select
                      value={target.status}
                      disabled={isBusy}
                      onChange={(e) => handleStatusChange(target, e.target.value as HighSignalTargetStatus)}
                      className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-white focus:outline-none focus:border-teal-500"
                    >
                      <option value="queued">Queued</option>
                      <option value="applied" disabled={pacing?.is_daily_capped && target.status === 'queued'}>
                        Applied {pacing?.is_daily_capped && target.status === 'queued' ? '(Daily Cap)' : ''}
                      </option>
                      <option value="outreach_sent">Warm Outreach Sent</option>
                      <option value="interviewing">Interviewing</option>
                      <option value="offer">Offer</option>
                      <option value="archived">Archived</option>
                    </select>

                    <button
                      onClick={() => onOpenOutreachForTarget(target.id)}
                      className="flex items-center space-x-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-cyan-600/20 hover:bg-cyan-600/30 text-cyan-200 border border-cyan-500/30 transition"
                    >
                      <Send className="w-3.5 h-3.5" />
                      <span>Outreach ({target.touchpoints?.length || 0})</span>
                    </button>

                    <button
                      onClick={() => setExpandedId(isExpanded ? null : target.id)}
                      className="flex items-center space-x-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-slate-700 hover:bg-slate-600 text-white transition"
                    >
                      <FileText className="w-3.5 h-3.5" />
                      <span>{isExpanded ? 'Hide Proof Docs' : 'SWE Docs'}</span>
                    </button>

                    <button
                      onClick={async () => {
                        setBusyId(target.id);
                        try {
                          await onPromoteTarget(target.id);
                        } finally {
                          setBusyId(null);
                        }
                      }}
                      disabled={isBusy || Boolean(target.linked_job_id)}
                      className={`flex items-center space-x-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition ${
                        target.linked_job_id
                          ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30 cursor-default'
                          : 'bg-slate-900 hover:bg-slate-700 text-slate-200 border-slate-700'
                      }`}
                      title="Opt-in copy to your main JobPulse Kanban Pipeline"
                    >
                      <ArrowUpRight className="w-3.5 h-3.5" />
                      <span>{target.linked_job_id ? 'In Pipeline' : 'Send to Pipeline'}</span>
                    </button>

                    <button
                      onClick={() => onDeleteTarget(target.id)}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-900 transition"
                      title="Remove from Focus Queue"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {/* Expandable SWE-Framed Resume & Proof Cover Letter */}
                {isExpanded && (
                  <div className="border-t border-slate-700/70 pt-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex space-x-1 bg-slate-900 p-1 rounded-lg border border-slate-700/70">
                        <button
                          onClick={() => setDocTab('resume')}
                          className={`flex items-center space-x-1.5 px-3 py-1 rounded-md text-xs font-semibold ${
                            docTab === 'resume' ? 'bg-teal-600 text-white' : 'text-slate-300 hover:text-white'
                          }`}
                        >
                          <FileText className="w-3.5 h-3.5" />
                          <span>SWE-Framed Resume</span>
                        </button>
                        <button
                          onClick={() => setDocTab('cover')}
                          className={`flex items-center space-x-1.5 px-3 py-1 rounded-md text-xs font-semibold ${
                            docTab === 'cover' ? 'bg-teal-600 text-white' : 'text-slate-300 hover:text-white'
                          }`}
                        >
                          <Mail className="w-3.5 h-3.5" />
                          <span>Proof-First Cover Letter</span>
                        </button>
                      </div>

                      <div className="flex items-center space-x-2">
                        <button
                          onClick={() => onRegenerateMaterials(target.id)}
                          className="flex items-center space-x-1 px-2.5 py-1 rounded-lg text-xs font-medium bg-slate-900 hover:bg-slate-700 text-slate-200 border border-slate-700"
                        >
                          <RefreshCw className="w-3.5 h-3.5" />
                          <span>Refresh with Latest Builds</span>
                        </button>
                        <button
                          onClick={() =>
                            handleCopy(
                              docTab === 'resume' ? target.tailored_swe_resume : target.tailored_cover_letter,
                              `${target.id}-${docTab}`
                            )
                          }
                          className="flex items-center space-x-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-500 text-white"
                        >
                          {copiedKey === `${target.id}-${docTab}` ? (
                            <>
                              <Check className="w-3.5 h-3.5" />
                              <span>Copied</span>
                            </>
                          ) : (
                            <>
                              <Copy className="w-3.5 h-3.5" />
                              <span>Copy Markdown</span>
                            </>
                          )}
                        </button>
                      </div>
                    </div>

                    <pre className="bg-slate-950/80 border border-slate-800 rounded-xl p-4 text-xs text-slate-200 whitespace-pre-wrap font-mono overflow-x-auto max-h-80 overflow-y-auto">
                      {docTab === 'resume' ? target.tailored_swe_resume : target.tailored_cover_letter}
                    </pre>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
