import React, { useState, useEffect } from 'react';
import { Sliders, TrendingUp, Save, Check } from 'lucide-react';
import { HighSignalAnalytics, HighSignalConfig, HighSignalTier } from '../../types';

interface SignalAnalyticsPanelProps {
  analytics: HighSignalAnalytics | null;
  config: HighSignalConfig | null;
  onSaveConfig: (updates: Partial<HighSignalConfig>) => Promise<void>;
}

export const SignalAnalyticsPanel: React.FC<SignalAnalyticsPanelProps> = ({
  analytics,
  config,
  onSaveConfig,
}) => {
  const [dailyCap, setDailyCap] = useState(3);
  const [weeklyCap, setWeeklyCap] = useState(15);
  const [maxAgeDays, setMaxAgeDays] = useState(7);
  const [minSignal, setMinSignal] = useState(65);
  const [avoidReposts, setAvoidReposts] = useState(true);
  const [tiers, setTiers] = useState<HighSignalTier[]>(['tier_1_swe', 'tier_2_hybrid']);
  const [keywordsText, setKeywordsText] = useState('Python, SQL, API, Backend, Automation, FastAPI');
  const [location, setLocation] = useState('');
  const [includeRemote, setIncludeRemote] = useState(true);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (!config) return;
    setDailyCap(config.daily_app_cap);
    setWeeklyCap(config.weekly_app_cap);
    setMaxAgeDays(config.max_posting_age_days);
    setMinSignal(config.min_signal_score);
    setAvoidReposts(config.avoid_reposts);
    setTiers(config.enabled_tiers || ['tier_1_swe', 'tier_2_hybrid']);
    setKeywordsText((config.target_keywords || []).join(', '));
    setLocation(config.location || '');
    setIncludeRemote(config.include_remote);
  }, [config]);

  const toggleTier = (tier: HighSignalTier) => {
    setTiers((prev) =>
      prev.includes(tier) ? prev.filter((t) => t !== tier) : [...prev, tier]
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    await onSaveConfig({
      daily_app_cap: dailyCap,
      weekly_app_cap: weeklyCap,
      max_posting_age_days: maxAgeDays,
      min_signal_score: minSignal,
      avoid_reposts: avoidReposts,
      enabled_tiers: tiers.length > 0 ? tiers : ['tier_1_swe'],
      target_keywords: keywordsText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
      location: location.trim(),
      include_remote: includeRemote,
    });
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Warm vs Cold Signal Metrics */}
      <div className="lg:col-span-6 space-y-4">
        <div className="bg-slate-800/70 border border-slate-700/70 rounded-2xl p-5 space-y-4">
          <h2 className="text-sm font-bold text-white flex items-center space-x-2">
            <TrendingUp className="w-4 h-4 text-emerald-400" />
            <span>Warm Outreach vs. Cold-Only Conversion</span>
          </h2>

          {analytics ? (
            <>
              <div className="grid grid-cols-2 gap-3">
                <div className="bg-emerald-500/10 border border-emerald-500/25 rounded-xl p-4 space-y-1">
                  <div className="text-xs text-emerald-300 font-semibold">Warm Outreach + Apply</div>
                  <div className="text-2xl font-black text-white">
                    {analytics.warm_outreach.interview_rate_percent}%
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {analytics.warm_outreach.interviewing} interviews / {analytics.warm_outreach.applied} applied
                  </div>
                </div>

                <div className="bg-slate-900/70 border border-slate-700 rounded-xl p-4 space-y-1">
                  <div className="text-xs text-slate-300 font-semibold">Cold Apply Only</div>
                  <div className="text-2xl font-black text-slate-200">
                    {analytics.cold_only.interview_rate_percent}%
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {analytics.cold_only.interviewing} interviews / {analytics.cold_only.applied} applied
                  </div>
                </div>
              </div>

              <div className="bg-slate-900/60 border border-slate-700/70 rounded-xl p-4 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-slate-300 font-semibold">Outreach Reply Rate</span>
                  <span className="text-cyan-300 font-bold">
                    {analytics.outreach_reply_rate_percent}% ({analytics.outreach_sent_total} sent)
                  </span>
                </div>
                <div className="border-t border-slate-800 pt-2 space-y-1.5">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                    Tier Breakdown
                  </div>
                  {[
                    { key: 'tier_1_swe', label: 'Tier 1 • Core SWE / Backend / Data' },
                    { key: 'tier_2_hybrid', label: 'Tier 2 • Hybrid Tech / Systems' },
                    { key: 'tier_3_broad', label: 'Tier 3 • Broad' },
                  ].map((row) => {
                    const stat = analytics.tier_breakdown?.[row.key] || {
                      total: 0,
                      applied: 0,
                      interviewing: 0,
                    };
                    return (
                      <div key={row.key} className="flex items-center justify-between text-xs">
                        <span className="text-slate-300">{row.label}</span>
                        <span className="text-slate-400 font-mono text-[11px]">
                          {stat.total} queued • {stat.applied} applied • {stat.interviewing} interviews
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-400">Loading signal analytics...</p>
          )}
        </div>
      </div>

      {/* Caps, Freshness & Tier Guardrails */}
      <form
        onSubmit={handleSave}
        className="lg:col-span-6 bg-slate-800/70 border border-slate-700/70 rounded-2xl p-5 space-y-4"
      >
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold text-white flex items-center space-x-2">
            <Sliders className="w-4 h-4 text-teal-400" />
            <span>High-Signal Guardrails &amp; Pacing Caps</span>
          </h2>
          {saved && (
            <span className="text-xs text-emerald-400 font-semibold flex items-center space-x-1">
              <Check className="w-3.5 h-3.5" />
              <span>Saved</span>
            </span>
          )}
        </div>

        <div className="grid grid-cols-2 gap-3">
          <label className="space-y-1 text-xs">
            <span className="text-slate-300 font-medium">Daily Application Cap</span>
            <input
              type="number"
              min={1}
              max={25}
              value={dailyCap}
              onChange={(e) => setDailyCap(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-white"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-300 font-medium">Weekly Application Cap</span>
            <input
              type="number"
              min={1}
              max={100}
              value={weeklyCap}
              onChange={(e) => setWeeklyCap(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-white"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-300 font-medium">Max Posting Age (days)</span>
            <input
              type="number"
              min={1}
              max={60}
              value={maxAgeDays}
              onChange={(e) => setMaxAgeDays(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-white"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="text-slate-300 font-medium">Min Signal Score (0-100)</span>
            <input
              type="number"
              min={0}
              max={100}
              value={minSignal}
              onChange={(e) => setMinSignal(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-white"
            />
          </label>
        </div>

        <div className="space-y-2">
          <span className="text-xs text-slate-300 font-medium">Enabled Target Tiers</span>
          <div className="flex flex-wrap gap-2">
            {(
              [
                { id: 'tier_1_swe', label: 'Tier 1: Core SWE / Backend / Data' },
                { id: 'tier_2_hybrid', label: 'Tier 2: Hybrid Tech / Systems' },
                { id: 'tier_3_broad', label: 'Tier 3: Broad' },
              ] as { id: HighSignalTier; label: string }[]
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => toggleTier(item.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition ${
                  tiers.includes(item.id)
                    ? 'bg-teal-600/25 text-teal-200 border-teal-500/50'
                    : 'bg-slate-900 text-slate-400 border-slate-700'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <label className="block space-y-1 text-xs">
          <span className="text-slate-300 font-medium">Target Keywords (comma-separated)</span>
          <input
            type="text"
            value={keywordsText}
            onChange={(e) => setKeywordsText(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-white"
          />
        </label>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center">
          <label className="space-y-1 text-xs">
            <span className="text-slate-300 font-medium">Preferred Location (optional)</span>
            <input
              type="text"
              placeholder="e.g. Irvine, CA or blank for Remote"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-white"
            />
          </label>
          <div className="space-y-2 pt-3">
            <label className="flex items-center space-x-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={avoidReposts}
                onChange={(e) => setAvoidReposts(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900 text-teal-500"
              />
              <span>Skip stale &amp; reposted listings</span>
            </label>
            <label className="flex items-center space-x-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={includeRemote}
                onChange={(e) => setIncludeRemote(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900 text-teal-500"
              />
              <span>Include Remote US roles</span>
            </label>
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            className="flex items-center space-x-1.5 px-4 py-2 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-500 text-white transition"
          >
            <Save className="w-3.5 h-3.5" />
            <span>Save Guardrails</span>
          </button>
        </div>
      </form>
    </div>
  );
};
