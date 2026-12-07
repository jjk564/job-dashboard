import React, { useState } from 'react';
import {
  Send,
  Plus,
  Copy,
  Check,
  Trash2,
  Sparkles,
  UserPlus,
  Clock,
} from 'lucide-react';
import {
  HighSignalTarget,
  OutreachTouchpoint,
  OutreachRole,
  OutreachChannel,
  OutreachStatus,
} from '../../types';

interface WarmOutreachPanelProps {
  touchpoints: OutreachTouchpoint[];
  targets: HighSignalTarget[];
  selectedTargetId: number | null;
  onClearSelectedTarget: () => void;
  onCreateTouchpoint: (payload: {
    target_id: number;
    contact_name: string;
    contact_role: OutreachRole;
    contact_url: string;
    channel: OutreachChannel;
    message_draft?: string;
  }) => Promise<void>;
  onUpdateTouchpoint: (id: number, payload: Partial<OutreachTouchpoint>) => Promise<void>;
  onDeleteTouchpoint: (id: number) => Promise<void>;
  onGenerateDraft: (targetId: number, role: OutreachRole, contactName: string) => Promise<string>;
}

const ROLE_LABELS: Record<OutreachRole, string> = {
  engineer: 'Peer Engineer',
  hiring_manager: 'Hiring Manager',
  recruiter: 'Recruiter',
};

export const WarmOutreachPanel: React.FC<WarmOutreachPanelProps> = ({
  touchpoints,
  targets,
  selectedTargetId,
  onClearSelectedTarget,
  onCreateTouchpoint,
  onUpdateTouchpoint,
  onDeleteTouchpoint,
  onGenerateDraft,
}) => {
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [showAdd, setShowAdd] = useState(false);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [generating, setGenerating] = useState(false);

  const [targetId, setTargetId] = useState<number>(selectedTargetId || targets[0]?.id || 0);
  const [contactName, setContactName] = useState('');
  const [contactRole, setContactRole] = useState<OutreachRole>('engineer');
  const [contactUrl, setContactUrl] = useState('');
  const [channel, setChannel] = useState<OutreachChannel>('linkedin');
  const [draft, setDraft] = useState('');

  const filtered = touchpoints.filter((tp) => {
    if (selectedTargetId && tp.target_id !== selectedTargetId) return false;
    if (statusFilter === 'all') return true;
    return tp.status === statusFilter;
  });

  const handleCopy = async (id: number, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1800);
    } catch {
      // Ignore clipboard failure
    }
  };

  const handlePreviewDraft = async () => {
    const activeTargetId = targetId || selectedTargetId || targets[0]?.id;
    if (!activeTargetId) return;
    setGenerating(true);
    try {
      const text = await onGenerateDraft(activeTargetId, contactRole, contactName);
      setDraft(text);
    } finally {
      setGenerating(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const activeTargetId = targetId || selectedTargetId || targets[0]?.id;
    if (!activeTargetId) return;
    await onCreateTouchpoint({
      target_id: activeTargetId,
      contact_name: contactName.trim(),
      contact_role: contactRole,
      contact_url: contactUrl.trim(),
      channel,
      message_draft: draft.trim() || undefined,
    });
    setContactName('');
    setContactUrl('');
    setDraft('');
    setShowAdd(false);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-800/60 border border-slate-700/60 rounded-2xl p-4">
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { id: 'all', label: 'All Touchpoints' },
            { id: 'draft', label: 'Drafts' },
            { id: 'sent', label: 'Sent' },
            { id: 'followed_up', label: 'Followed Up' },
            { id: 'replied', label: 'Replied' },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setStatusFilter(tab.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                statusFilter === tab.id
                  ? 'bg-cyan-600 text-white'
                  : 'bg-slate-900/70 text-slate-300 hover:bg-slate-700/70'
              }`}
            >
              {tab.label}
            </button>
          ))}
          {selectedTargetId && (
            <button
              onClick={onClearSelectedTarget}
              className="px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-amber-500/15 text-amber-300 border border-amber-500/30"
            >
              Filtered by Role • Clear
            </button>
          )}
        </div>

        <button
          onClick={() => {
            if (!targetId && targets[0]) setTargetId(selectedTargetId || targets[0].id);
            setShowAdd((prev) => !prev);
          }}
          disabled={targets.length === 0}
          className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white transition"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>New Outreach Touchpoint</span>
        </button>
      </div>

      {showAdd && targets.length > 0 && (
        <form
          onSubmit={handleCreate}
          className="bg-slate-800/80 border border-slate-700 rounded-2xl p-5 space-y-3"
        >
          <div className="text-xs font-bold uppercase tracking-wider text-cyan-300 flex items-center space-x-2">
            <UserPlus className="w-4 h-4" />
            <span>Log Warm Outreach (Engineer, Hiring Manager, or Recruiter)</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <select
              value={targetId || selectedTargetId || targets[0]?.id || ''}
              onChange={(e) => setTargetId(Number(e.target.value))}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-500"
            >
              {targets.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.company} — {t.title}
                </option>
              ))}
            </select>
            <input
              type="text"
              placeholder="Contact Name (optional)"
              value={contactName}
              onChange={(e) => setContactName(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-500"
            />
            <select
              value={contactRole}
              onChange={(e) => setContactRole(e.target.value as OutreachRole)}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-500"
            >
              <option value="engineer">Peer Engineer</option>
              <option value="hiring_manager">Hiring Manager</option>
              <option value="recruiter">Recruiter</option>
            </select>
            <select
              value={channel}
              onChange={(e) => setChannel(e.target.value as OutreachChannel)}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-500"
            >
              <option value="linkedin">LinkedIn DM</option>
              <option value="email">Email</option>
              <option value="github">GitHub</option>
              <option value="other">Other</option>
            </select>
          </div>

          <input
            type="url"
            placeholder="LinkedIn Profile / Email / Contact URL (optional)"
            value={contactUrl}
            onChange={(e) => setContactUrl(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-500"
          />

          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-xs text-slate-400">Tailored Outreach Note (cites your best matching Airtight Build)</span>
              <button
                type="button"
                onClick={handlePreviewDraft}
                disabled={generating}
                className="flex items-center space-x-1 text-xs font-semibold text-cyan-300 hover:text-cyan-200"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>{generating ? 'Drafting...' : 'Auto-Draft Note'}</span>
              </button>
            </div>
            <textarea
              rows={4}
              placeholder="Click Auto-Draft Note or leave blank to auto-generate on save..."
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-cyan-500"
            />
          </div>

          <div className="flex justify-end space-x-2">
            <button
              type="button"
              onClick={() => setShowAdd(false)}
              className="px-3 py-1.5 rounded-lg text-xs text-slate-300 hover:bg-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-1.5 rounded-lg text-xs font-semibold bg-cyan-600 hover:bg-cyan-500 text-white"
            >
              Save Touchpoint
            </button>
          </div>
        </form>
      )}

      {filtered.length === 0 ? (
        <div className="bg-slate-800/50 border border-slate-700/60 rounded-2xl p-10 text-center space-y-2">
          <Send className="w-7 h-7 text-cyan-400 mx-auto" />
          <p className="text-sm font-semibold text-slate-200">No warm outreach touchpoints yet</p>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            Every target queued by the Quality-First Copilot gets an initial outreach draft automatically. Pair each application with a 2-sentence note to an engineer or hiring manager.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((tp) => {
            const followUpDue =
              tp.status === 'sent' && tp.follow_up_due_at && new Date(tp.follow_up_due_at) <= new Date();
            return (
              <div
                key={tp.id}
                className="bg-slate-800/70 border border-slate-700/70 rounded-2xl p-4 space-y-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-bold text-white">
                        {tp.target_company || 'Target Company'} — {tp.target_title || 'Role'}
                      </span>
                      <span className="text-[11px] px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 font-semibold">
                        {ROLE_LABELS[tp.contact_role] || tp.contact_role}
                      </span>
                      <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-900 text-slate-300 border border-slate-700 uppercase">
                        {tp.channel}
                      </span>
                      {followUpDue && (
                        <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/30 flex items-center space-x-1 font-semibold">
                          <Clock className="w-3 h-3" />
                          <span>Follow-Up Due</span>
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Contact: {tp.contact_name || 'Unassigned — find an engineer/recruiter on LinkedIn'}
                    </p>
                  </div>

                  <div className="flex items-center space-x-2">
                    <select
                      value={tp.status}
                      onChange={(e) =>
                        onUpdateTouchpoint(tp.id, { status: e.target.value as OutreachStatus })
                      }
                      className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-white focus:outline-none focus:border-cyan-500"
                    >
                      <option value="draft">Draft</option>
                      <option value="sent">Sent (4d follow-up)</option>
                      <option value="followed_up">Followed Up</option>
                      <option value="replied">Replied</option>
                      <option value="no_response">No Response</option>
                    </select>

                    <button
                      onClick={() => handleCopy(tp.id, tp.message_draft)}
                      className="flex items-center space-x-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-500 text-white"
                    >
                      {copiedId === tp.id ? (
                        <>
                          <Check className="w-3.5 h-3.5" />
                          <span>Copied</span>
                        </>
                      ) : (
                        <>
                          <Copy className="w-3.5 h-3.5" />
                          <span>Copy Note</span>
                        </>
                      )}
                    </button>

                    <button
                      onClick={() => onDeleteTouchpoint(tp.id)}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-900"
                      title="Delete touchpoint"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 text-xs text-slate-200 whitespace-pre-wrap">
                  {tp.message_draft}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
