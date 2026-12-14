import React, { useState, useEffect } from 'react';
import {
  ShieldAlert,
  ShieldCheck,
  Search,
  ExternalLink,
  Archive,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
} from 'lucide-react';
import { PipelineScamAuditItem, RecruiterVerificationResult } from '../../types';
import { api } from '../../api/client';

export const ScamShieldPanel: React.FC = () => {
  const [senderInput, setSenderInput] = useState('');
  const [companyInput, setCompanyInput] = useState('');
  const [verifying, setVerifying] = useState(false);
  const [verifyErr, setVerifyErr] = useState<string | null>(null);
  const [result, setResult] = useState<RecruiterVerificationResult | null>(null);

  const [auditItems, setAuditItems] = useState<PipelineScamAuditItem[]>([]);
  const [loadingAudit, setLoadingAudit] = useState(true);
  const [archivingId, setArchivingId] = useState<number | null>(null);

  const loadAudit = async () => {
    setLoadingAudit(true);
    try {
      const items = await api.highSignal.getScamAudit();
      setAuditItems(items);
    } catch (err) {
      console.error('Failed to load scam audit:', err);
    } finally {
      setLoadingAudit(false);
    }
  };

  useEffect(() => {
    loadAudit();
  }, []);

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!senderInput.trim()) return;
    setVerifying(true);
    setVerifyErr(null);
    try {
      const res = await api.highSignal.verifySender({
        sender: senderInput.trim(),
        company: companyInput.trim() || undefined,
      });
      setResult(res);
    } catch (err) {
      setVerifyErr(err instanceof Error ? err.message : 'Verification failed');
    } finally {
      setVerifying(false);
    }
  };

  const handleArchiveJob = async (jobId: number) => {
    setArchivingId(jobId);
    try {
      await api.updateJob(jobId, { status: 'ARCHIVED' });
      setAuditItems((prev) => prev.filter((item) => item.id !== jobId));
    } finally {
      setArchivingId(null);
    }
  };

  const verdictStyles: Record<string, string> = {
    scam_likely: 'bg-rose-500/15 border-rose-500/40 text-rose-200',
    suspicious: 'bg-amber-500/15 border-amber-500/40 text-amber-200',
    verified_in_pipeline: 'bg-emerald-500/15 border-emerald-500/40 text-emerald-200',
    unverified: 'bg-slate-800 border-slate-600 text-slate-200',
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Left: Inbound Recruiter Email & RDAP Domain Verifier */}
      <div className="lg:col-span-6 bg-slate-800/70 border border-slate-700/70 rounded-2xl p-5 space-y-4">
        <div>
          <h2 className="text-sm font-bold text-white flex items-center space-x-2">
            <ShieldCheck className="w-4 h-4 text-teal-400" />
            <span>Verify Inbound Recruiter Email / Domain</span>
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Paste any recruiter email line (e.g. <code>Gabrielle Rossi &lt;gabrielle@chesapeakecontrolscareers.com&gt;</code>) to cross-check your Pipeline history and live Verisign/IANA RDAP domain registration age.
          </p>
        </div>

        <form onSubmit={handleVerify} className="space-y-3">
          <input
            type="text"
            required
            placeholder="Recruiter email, From: header, or domain..."
            value={senderInput}
            onChange={(e) => setSenderInput(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
          />
          <div className="flex gap-2">
            <input
              type="text"
              placeholder="Claimed company name (optional)"
              value={companyInput}
              onChange={(e) => setCompanyInput(e.target.value)}
              className="flex-1 bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
            <button
              type="submit"
              disabled={verifying}
              className="flex items-center space-x-1.5 px-4 py-2 rounded-lg text-xs font-bold bg-teal-600 hover:bg-teal-500 disabled:opacity-50 text-white transition shrink-0"
            >
              <Search className="w-3.5 h-3.5" />
              <span>{verifying ? 'Checking RDAP...' : 'Verify Sender'}</span>
            </button>
          </div>
        </form>

        {verifyErr && (
          <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/30 text-xs text-rose-200">
            {verifyErr}
          </div>
        )}

        {result && (
          <div className="space-y-3 pt-1">
            <div className={`p-4 rounded-xl border ${verdictStyles[result.verdict] || verdictStyles.unverified}`}>
              <div className="flex items-center justify-between">
                <span className="text-sm font-extrabold">{result.verdict_label}</span>
                <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-slate-950/60">
                  Risk {result.risk_score}/100
                </span>
              </div>
              <div className="text-xs mt-1 opacity-90">
                Domain: <strong className="font-mono">{result.domain || 'Unknown'}</strong>
                {result.likely_official_domain && (
                  <span>
                    {' '}• Expected real domain:{' '}
                    <strong className="font-mono underline">{result.likely_official_domain}</strong>
                  </span>
                )}
              </div>
              {result.rdap.checked && result.rdap.registered_at && (
                <div className="text-[11px] mt-1 font-mono opacity-85">
                  RDAP Registered: {result.rdap.registered_at.slice(0, 10)} ({result.rdap.age_days} days old)
                  {result.rdap.registrar ? ` • Registrar: ${result.rdap.registrar}` : ''}
                </div>
              )}
            </div>

            <div className="space-y-2">
              {result.findings.map((f, idx) => (
                <div
                  key={idx}
                  className="bg-slate-900/80 border border-slate-700/70 rounded-xl p-3 text-xs space-y-0.5"
                >
                  <div className="font-bold flex items-center space-x-1.5">
                    {f.severity === 'ok' ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                    ) : (
                      <AlertTriangle
                        className={`w-3.5 h-3.5 shrink-0 ${
                          f.severity === 'critical' || f.severity === 'high'
                            ? 'text-rose-400'
                            : 'text-amber-400'
                        }`}
                      />
                    )}
                    <span className="text-white">{f.title}</span>
                  </div>
                  <p className="text-slate-400 pl-5">{f.detail}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Right: Pipeline Scam & Shell-Listing Audit */}
      <div className="lg:col-span-6 bg-slate-800/70 border border-slate-700/70 rounded-2xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-white flex items-center space-x-2">
              <ShieldAlert className="w-4 h-4 text-rose-400" />
              <span>Pipeline Scam &amp; Shell-Listing Audit</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Flags active jobs in your Pipeline matching abused QuickBooks trial links, stolen descriptions, or aggregator bait. (Future Autopilot &amp; High-Signal runs block high-risk listings automatically.)
            </p>
          </div>
          <button
            onClick={loadAudit}
            className="p-2 rounded-lg bg-slate-900 hover:bg-slate-700 text-slate-300 border border-slate-700 transition"
            title="Re-scan Pipeline"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>

        {loadingAudit ? (
          <p className="text-xs text-slate-400 py-8 text-center">Scanning Pipeline jobs...</p>
        ) : auditItems.length === 0 ? (
          <div className="bg-slate-900/50 border border-slate-800 rounded-xl p-8 text-center space-y-1.5">
            <ShieldCheck className="w-6 h-6 text-emerald-400 mx-auto" />
            <p className="text-xs font-semibold text-slate-200">No suspicious listings in your active Pipeline</p>
          </div>
        ) : (
          <div className="space-y-3 max-h-[480px] overflow-y-auto pr-1">
            {auditItems.map((item) => (
              <div
                key={item.id}
                className="bg-slate-900/80 border border-slate-700/70 rounded-xl p-3.5 space-y-2"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full border ${
                          item.risk_level === 'high'
                            ? 'bg-rose-500/15 text-rose-300 border-rose-500/40'
                            : 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                        }`}
                      >
                        {item.risk_level} risk ({item.risk_score})
                      </span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                        {item.status} • {item.source}
                      </span>
                    </div>
                    <div className="text-xs font-bold text-white mt-1 flex items-center space-x-1.5">
                      <span>
                        {item.company} — {item.title}
                      </span>
                      {item.url && (
                        <a
                          href={item.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-slate-400 hover:text-teal-300"
                        >
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      )}
                    </div>
                  </div>

                  <button
                    onClick={() => handleArchiveJob(item.id)}
                    disabled={archivingId === item.id}
                    className="flex items-center space-x-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-slate-800 hover:bg-rose-950/80 text-slate-300 hover:text-rose-200 border border-slate-700 transition shrink-0"
                  >
                    <Archive className="w-3 h-3" />
                    <span>{archivingId === item.id ? 'Archiving...' : 'Archive'}</span>
                  </button>
                </div>

                <ul className="space-y-1 text-[11px] text-slate-300">
                  {item.signals.map((sig, sIdx) => (
                    <li key={sIdx} className="flex items-start space-x-1.5">
                      <span className="text-rose-400">•</span>
                      <span>{sig.reason}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
