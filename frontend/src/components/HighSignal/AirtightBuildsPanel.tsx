import React, { useState } from 'react';
import {
  FolderGit2,
  Plus,
  Sparkles,
  ExternalLink,
  Trash2,
  CheckCircle2,
  Edit3,
  Save,
  X,
} from 'lucide-react';
import { PortfolioProject } from '../../types';

interface AirtightBuildsPanelProps {
  projects: PortfolioProject[];
  onCreateProject: (payload: Partial<PortfolioProject>) => Promise<void>;
  onUpdateProject: (id: number, payload: Partial<PortfolioProject>) => Promise<void>;
  onDeleteProject: (id: number) => Promise<void>;
  onSeedStarters: () => Promise<void>;
}

const EMPTY_FORM = {
  name: '',
  tagline: '',
  problem_statement: '',
  architecture_summary: '',
  tech_stack_text: '',
  github_url: '',
  live_url: '',
  test_proof: '',
  measurable_outcomes: '',
  is_featured: true,
};

export const AirtightBuildsPanel: React.FC<AirtightBuildsPanelProps> = ({
  projects,
  onCreateProject,
  onUpdateProject,
  onDeleteProject,
  onSeedStarters,
}) => {
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [seeding, setSeeding] = useState(false);

  const startEdit = (proj: PortfolioProject) => {
    setEditingId(proj.id);
    setForm({
      name: proj.name,
      tagline: proj.tagline,
      problem_statement: proj.problem_statement,
      architecture_summary: proj.architecture_summary,
      tech_stack_text: (proj.tech_stack || []).join(', '),
      github_url: proj.github_url,
      live_url: proj.live_url,
      test_proof: proj.test_proof,
      measurable_outcomes: proj.measurable_outcomes,
      is_featured: proj.is_featured,
    });
    setShowForm(true);
  };

  const resetForm = () => {
    setEditingId(null);
    setForm(EMPTY_FORM);
    setShowForm(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) return;
    const payload: Partial<PortfolioProject> = {
      name: form.name.trim(),
      tagline: form.tagline.trim(),
      problem_statement: form.problem_statement.trim(),
      architecture_summary: form.architecture_summary.trim(),
      tech_stack: form.tech_stack_text
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
      github_url: form.github_url.trim(),
      live_url: form.live_url.trim(),
      test_proof: form.test_proof.trim(),
      measurable_outcomes: form.measurable_outcomes.trim(),
      is_featured: form.is_featured,
    };

    if (editingId !== null) {
      await onUpdateProject(editingId, payload);
    } else {
      await onCreateProject(payload);
    }
    resetForm();
  };

  const handleSeed = async () => {
    setSeeding(true);
    try {
      await onSeedStarters();
    } finally {
      setSeeding(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-800/60 border border-slate-700/60 rounded-2xl p-4">
        <div>
          <h2 className="text-sm font-bold text-white flex items-center space-x-2">
            <FolderGit2 className="w-4 h-4 text-emerald-400" />
            <span>Airtight Builds (Portfolio Proof Engine)</span>
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Define 2–3 production-grade projects with architecture, runnable links, tests, and outcomes. High-Signal Mode automatically injects the closest matching builds into your SWE resumes, cover letters, and warm outreach.
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <button
            onClick={handleSeed}
            disabled={seeding}
            className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border border-emerald-500/30 transition"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>{seeding ? 'Loading...' : 'Load Starter Templates'}</span>
          </button>
          <button
            onClick={() => {
              setEditingId(null);
              setForm(EMPTY_FORM);
              setShowForm((prev) => !prev);
            }}
            className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-500 text-white transition"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Build</span>
          </button>
        </div>
      </div>

      {showForm && (
        <form
          onSubmit={handleSubmit}
          className="bg-slate-800/80 border border-slate-700 rounded-2xl p-5 space-y-3"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-teal-300">
              {editingId !== null ? 'Edit Airtight Build' : 'Add Airtight Build'}
            </span>
            <button type="button" onClick={resetForm} className="text-slate-400 hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              type="text"
              required
              placeholder="Project Name (e.g. Alpaca Trading Bot)"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
            <input
              type="text"
              placeholder="One-line Tagline"
              value={form.tagline}
              onChange={(e) => setForm({ ...form, tagline: e.target.value })}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
            <input
              type="url"
              placeholder="GitHub Repo URL"
              value={form.github_url}
              onChange={(e) => setForm({ ...form, github_url: e.target.value })}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
            <input
              type="url"
              placeholder="Live Demo / Deployed URL (optional)"
              value={form.live_url}
              onChange={(e) => setForm({ ...form, live_url: e.target.value })}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
          </div>

          <input
            type="text"
            placeholder="Tech Stack (comma-separated, e.g. Python, FastAPI, SQLite, pandas, REST API, Pytest)"
            value={form.tech_stack_text}
            onChange={(e) => setForm({ ...form, tech_stack_text: e.target.value })}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
          />

          <textarea
            rows={2}
            placeholder="Problem Statement — what concrete pain point does this solve?"
            value={form.problem_statement}
            onChange={(e) => setForm({ ...form, problem_statement: e.target.value })}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
          />
          <textarea
            rows={2}
            placeholder="Architecture Summary — services, data flow, async/API design"
            value={form.architecture_summary}
            onChange={(e) => setForm({ ...form, architecture_summary: e.target.value })}
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              type="text"
              placeholder="Test / Verification Proof (e.g. 50+ pytest tests, CI passing)"
              value={form.test_proof}
              onChange={(e) => setForm({ ...form, test_proof: e.target.value })}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
            <input
              type="text"
              placeholder="Measurable Outcomes (e.g. Cuts prep time 70%, 15+ boards)"
              value={form.measurable_outcomes}
              onChange={(e) => setForm({ ...form, measurable_outcomes: e.target.value })}
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-teal-500"
            />
          </div>

          <div className="flex items-center justify-between pt-1">
            <label className="flex items-center space-x-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={form.is_featured}
                onChange={(e) => setForm({ ...form, is_featured: e.target.checked })}
                className="rounded border-slate-600 bg-slate-900 text-teal-500"
              />
              <span>Featured in SWE Resume &amp; Outreach Generation</span>
            </label>

            <div className="flex items-center space-x-2">
              <button
                type="button"
                onClick={resetForm}
                className="px-3 py-1.5 rounded-lg text-xs text-slate-300 hover:bg-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="flex items-center space-x-1.5 px-4 py-1.5 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-500 text-white"
              >
                <Save className="w-3.5 h-3.5" />
                <span>{editingId !== null ? 'Save Changes' : 'Add Build'}</span>
              </button>
            </div>
          </div>
        </form>
      )}

      {projects.length === 0 ? (
        <div className="bg-slate-800/50 border border-slate-700/60 rounded-2xl p-10 text-center space-y-2">
          <FolderGit2 className="w-7 h-7 text-emerald-400 mx-auto" />
          <p className="text-sm font-semibold text-slate-200">No Airtight Builds configured yet</p>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            Click <strong>Load Starter Templates</strong> to seed editable cards for JobPulse, Alpaca Trading Bot, and Nexus Master OS, or add your own project.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {projects.map((proj) => (
            <div
              key={proj.id}
              className="bg-slate-800/70 border border-slate-700/70 rounded-2xl p-5 flex flex-col justify-between space-y-4"
            >
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center space-x-2">
                      <h3 className="text-sm font-bold text-white">{proj.name}</h3>
                      {proj.is_featured && (
                        <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                          Featured
                        </span>
                      )}
                    </div>
                    {proj.tagline && <p className="text-xs text-slate-400 mt-0.5">{proj.tagline}</p>}
                  </div>
                  <div className="flex items-center space-x-1 shrink-0">
                    <button
                      onClick={() => startEdit(proj)}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-700"
                      title="Edit build"
                    >
                      <Edit3 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => onDeleteProject(proj.id)}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-700"
                      title="Delete build"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                {proj.problem_statement && (
                  <p className="text-xs text-slate-300 leading-relaxed">
                    <span className="font-semibold text-slate-200">Problem: </span>
                    {proj.problem_statement}
                  </p>
                )}

                {proj.architecture_summary && (
                  <p className="text-xs text-slate-300 leading-relaxed">
                    <span className="font-semibold text-slate-200">Architecture: </span>
                    {proj.architecture_summary}
                  </p>
                )}

                {proj.test_proof && (
                  <div className="flex items-start space-x-1.5 text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/20 rounded-lg p-2">
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                    <span>{proj.test_proof}</span>
                  </div>
                )}

                {proj.measurable_outcomes && (
                  <p className="text-xs text-teal-200">
                    <span className="font-semibold text-teal-300">Outcome: </span>
                    {proj.measurable_outcomes}
                  </p>
                )}

                {proj.tech_stack && proj.tech_stack.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {proj.tech_stack.map((tech) => (
                      <span
                        key={tech}
                        className="text-[11px] px-2 py-0.5 rounded-md bg-slate-900 text-slate-300 border border-slate-700 font-mono"
                      >
                        {tech}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex items-center space-x-3 pt-2 border-t border-slate-700/60 text-xs">
                {proj.github_url && (
                  <a
                    href={proj.github_url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center space-x-1 text-teal-400 hover:text-teal-300 font-medium"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    <span>GitHub Repo</span>
                  </a>
                )}
                {proj.live_url && (
                  <a
                    href={proj.live_url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center space-x-1 text-emerald-400 hover:text-emerald-300 font-medium"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    <span>Live Proof</span>
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
