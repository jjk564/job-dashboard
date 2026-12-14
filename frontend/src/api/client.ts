import {
  Job,
  Profile,
  Skill,
  DiscoveredJob,
  Metrics,
  AutofillPayload,
  FitBreakdown,
  SearchProfile,
  AutopilotConfig,
  AutopilotRunSummary,
  AutopilotJobResult,
  AnsweredQuestion,
  HighSignalConfig,
  PacingStatus,
  PortfolioProject,
  HighSignalTarget,
  OutreachTouchpoint,
  HighSignalCopilotSummary,
  HighSignalAnalytics,
  RecruiterVerificationResult,
  PipelineScamAuditItem,
} from '../types';

const API_BASE = '/api';

export const api = {
  // Jobs
  async getJobs(status?: string, priority?: string): Promise<Job[]> {
    const params = new URLSearchParams();
    if (status) params.append('status', status);
    if (priority) params.append('priority', priority);
    const res = await fetch(`${API_BASE}/jobs?${params.toString()}`);
    if (!res.ok) throw new Error('Failed to fetch jobs');
    return res.json();
  },

  async getJob(id: number): Promise<Job> {
    const res = await fetch(`${API_BASE}/jobs/${id}`);
    if (!res.ok) throw new Error('Failed to fetch job');
    return res.json();
  },

  async createJob(job: Partial<Job>): Promise<Job> {
    const res = await fetch(`${API_BASE}/jobs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(job),
    });
    if (!res.ok) throw new Error('Failed to create job');
    return res.json();
  },

  async updateJob(id: number, updates: Partial<Job>): Promise<Job> {
    const res = await fetch(`${API_BASE}/jobs/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    });
    if (!res.ok) throw new Error('Failed to update job');
    return res.json();
  },

  async deleteJob(id: number): Promise<void> {
    const res = await fetch(`${API_BASE}/jobs/${id}`, { method: 'DELETE' });
    if (!res.ok) throw new Error('Failed to delete job');
  },

  async addActivity(jobId: number, activity: { activity_type: string; title: string; details?: string }): Promise<void> {
    const res = await fetch(`${API_BASE}/jobs/${jobId}/activities`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(activity),
    });
    if (!res.ok) throw new Error('Failed to add activity');
  },

  async checkJobStatus(id: number): Promise<Job> {
    const res = await fetch(`${API_BASE}/jobs/${id}/check-status`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to verify job status');
    return res.json();
  },

  async checkAllJobStatuses(): Promise<{ checked: number; expired_found: number; jobs: Job[] }> {
    const res = await fetch(`${API_BASE}/jobs/check-all-status`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to verify pipeline jobs');
    return res.json();
  },

  async archiveExpiredJobs(): Promise<{ archived: number; jobs: Job[] }> {
    const res = await fetch(`${API_BASE}/jobs/archive-expired`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to archive expired jobs');
    return res.json();
  },

  // Discovery & URL import
  async searchDiscoveredJobs(
    query?: string,
    source?: string,
    adzunaAppId?: string,
    adzunaAppKey?: string,
    usOnly: boolean = true,
    location?: string,
    radius?: number,
    includeRemote: boolean = true,
    minSalary?: number,
    includeUndisclosedSalary: boolean = true,
    forceRefresh: boolean = false,
    track?: string
  ): Promise<DiscoveredJob[]> {
    const params = new URLSearchParams();
    if (query) params.append('query', query);
    if (source && source !== 'all') params.append('source', source);
    if (adzunaAppId) params.append('adzuna_app_id', adzunaAppId);
    if (adzunaAppKey) params.append('adzuna_app_key', adzunaAppKey);
    params.append('us_only', String(usOnly));
    if (location && location.trim()) params.append('location', location.trim());
    if (radius) params.append('radius', String(radius));
    params.append('include_remote', String(includeRemote));
    if (minSalary && minSalary > 0) params.append('min_salary', String(minSalary));
    params.append('include_undisclosed_salary', String(includeUndisclosedSalary));
    if (track && track !== 'either' && track !== 'all') params.append('track', track);
    if (forceRefresh) params.append('force_refresh', 'true');

    const res = await fetch(`${API_BASE}/discovery/search?${params.toString()}`);
    if (!res.ok) throw new Error('Failed to search jobs');
    return res.json();
  },

  async importJobUrl(url: string): Promise<Partial<Job>> {
    const res = await fetch(`${API_BASE}/discovery/import-url`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Import failed' }));
      throw new Error(err.detail || 'Failed to import from URL');
    }
    return res.json();
  },

  // Profile & Skills
  async getProfile(): Promise<Profile> {
    const res = await fetch(`${API_BASE}/profile`);
    if (!res.ok) throw new Error('Failed to fetch profile');
    return res.json();
  },

  async updateProfile(profile: Partial<Profile>): Promise<Profile> {
    const res = await fetch(`${API_BASE}/profile`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile),
    });
    if (!res.ok) throw new Error('Failed to update profile');
    return res.json();
  },

  async getSkills(): Promise<Skill[]> {
    const res = await fetch(`${API_BASE}/profile/skills`);
    if (!res.ok) throw new Error('Failed to fetch skills');
    return res.json();
  },

  async addSkill(name: string, category: string, proficiency: string): Promise<Skill> {
    const res = await fetch(`${API_BASE}/profile/skills`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, category, proficiency }),
    });
    if (!res.ok) throw new Error('Failed to add skill');
    return res.json();
  },

  async deleteSkill(id: number): Promise<void> {
    const res = await fetch(`${API_BASE}/profile/skills/${id}`, { method: 'DELETE' });
    if (!res.ok) throw new Error('Failed to delete skill');
  },

  // Search Profiles (Multi-Profile per-user search criteria & directives)
  async getSearchProfiles(): Promise<SearchProfile[]> {
    const res = await fetch(`${API_BASE}/search-profiles`);
    if (!res.ok) throw new Error('Failed to fetch search profiles');
    return res.json();
  },

  async createSearchProfile(profile: Omit<SearchProfile, 'id' | 'created_at' | 'updated_at'>): Promise<SearchProfile> {
    const res = await fetch(`${API_BASE}/search-profiles`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile),
    });
    if (!res.ok) throw new Error('Failed to create search profile');
    return res.json();
  },

  async updateSearchProfile(id: number, updates: Partial<SearchProfile>): Promise<SearchProfile> {
    const res = await fetch(`${API_BASE}/search-profiles/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    });
    if (!res.ok) throw new Error('Failed to update search profile');
    return res.json();
  },

  async deleteSearchProfile(id: number): Promise<void> {
    const res = await fetch(`${API_BASE}/search-profiles/${id}`, { method: 'DELETE' });
    if (!res.ok) throw new Error('Failed to delete search profile');
  },

  async scorePipelineWithProfile(id: number): Promise<{ profile_id: number; profile_name: string; jobs_scored: number; jobs: Job[] }> {
    const res = await fetch(`${API_BASE}/search-profiles/${id}/score-pipeline`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to score pipeline with profile');
    return res.json();
  },

  async getDirectives(): Promise<{ companies: string[]; keywords: string[]; profiles_count: number }> {
    const res = await fetch(`${API_BASE}/directives`);
    if (!res.ok) throw new Error('Failed to fetch directives');
    return res.json();
  },

  // Assistant & Copilot
  async analyzeJobMatch(jobId: number): Promise<FitBreakdown> {
    const res = await fetch(`${API_BASE}/assistant/${jobId}/match`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to analyze match');
    return res.json();
  },

  async generateDocument(
    jobId: number,
    docType: string,
    tone: string = 'professional',
    customInstructions?: string,
    provider: string = 'template',
    apiKey?: string
  ): Promise<{ doc_type: string; content: string; provider_used: string }> {
    const res = await fetch(`${API_BASE}/assistant/${jobId}/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        doc_type: docType,
        tone,
        custom_instructions: customInstructions,
        provider,
        api_key: apiKey,
      }),
    });
    if (!res.ok) throw new Error('Failed to generate document');
    return res.json();
  },

  async getAutofillPayload(jobId: number): Promise<AutofillPayload> {
    const res = await fetch(`${API_BASE}/assistant/${jobId}/autofill-payload`);
    if (!res.ok) throw new Error('Failed to fetch autofill payload');
    return res.json();
  },

  async launchBrowserAssistant(jobId: number): Promise<{ success: boolean; message: string }> {
    const res = await fetch(`${API_BASE}/assistant/${jobId}/launch-browser`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to launch browser assistant');
    return res.json();
  },

  async startSpeedRun(
    jobIds?: number[],
    mode: 'playwright' | 'native_chrome' = 'playwright'
  ): Promise<{ success: boolean; message: string; count: number; mode?: string; active_url?: string }> {
    const res = await fetch(`${API_BASE}/assistant/speed-run/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...(jobIds ? { job_ids: jobIds } : {}), mode }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to start speed-run' }));
      throw new Error(err.detail || 'Failed to start speed-run');
    }
    return res.json();
  },

  async stageNativeBrowserQueue(
    jobIds?: number[],
    openBrowser: boolean = true
  ): Promise<{ success: boolean; message: string; count: number; active_url?: string }> {
    const res = await fetch(`${API_BASE}/assistant/stage-browser-queue`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_ids: jobIds, open_browser: openBrowser }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to stage Regular Chrome autofill' }));
      throw new Error(err.detail || 'Failed to stage Regular Chrome autofill');
    }
    return res.json();
  },

  async generateApplicationKit(jobId: number): Promise<{
    provider_used: string;
    why_hook: string;
    intro_email: string;
    linkedin_note: string;
    salary_line: string;
    talking_points: string[];
    screening_answers: { q: string; a: string }[];
    cover_letter_markdown: string;
  }> {
    const res = await fetch(`${API_BASE}/assistant/${jobId}/application-kit`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to generate application kit');
    return res.json();
  },

  async mintResumePacket(jobId: number): Promise<{
    slug: string;
    label: string;
    url: string;
    pdf_url: string;
  }> {
    const res = await fetch(`${API_BASE}/assistant/${jobId}/mint-packet`, { method: 'POST' });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to mint packet' }));
      throw new Error(err.detail || 'Failed to mint packet');
    }
    return res.json();
  },

  async getResumeBlocks(): Promise<{
    count: number;
    blocks: { id: string; type: string; tags: string[]; title: string; content: string; priority: number }[];
  }> {
    const res = await fetch(`${API_BASE}/profile/resume-blocks`);
    if (!res.ok) throw new Error('Failed to chunk resume blocks');
    return res.json();
  },

  // Hadoku Scraper Worker & Corpus Sync
  async getScraperStatus(): Promise<{
    vault_key_configured: boolean;
    vault_key_source: string;
    resume_api: { online: boolean; status: number | null };
    jobplatform_api: { online: boolean; status: number | null };
    scraper_api: { online: boolean; active_targets: number };
  }> {
    const res = await fetch(`${API_BASE}/scraper/status`);
    if (!res.ok) throw new Error('Failed to fetch scraper status');
    return res.json();
  },

  async matchScraperCompanies(names: string[]): Promise<{
    results: {
      query: string;
      matched: boolean;
      ats: string | null;
      slug: string | null;
      company_name: string | null;
      n_jobs: number;
      sample_titles: string[];
      domain: string | null;
    }[];
  }> {
    const res = await fetch(`${API_BASE}/scraper/match-companies`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ names }),
    });
    if (!res.ok) throw new Error('Failed to match companies on scraper');
    return res.json();
  },

  async triggerScraperRun(): Promise<{ triggered: boolean; status_code?: number; error?: string }> {
    const res = await fetch(`${API_BASE}/scraper/trigger`, { method: 'POST' });
    if (!res.ok) throw new Error('Failed to trigger scraper');
    return res.json();
  },

  async syncScraperCorpus(limit: number = 40, minScore: number = 65): Promise<{
    fetched: number;
    inserted: number;
    skipped: number;
    profile_used: string;
  }> {
    const res = await fetch(`${API_BASE}/scraper/sync-corpus?limit=${limit}&min_score=${minScore}`, {
      method: 'POST',
    });
    if (!res.ok) throw new Error('Failed to sync scraper corpus');
    return res.json();
  },

  // Analytics
  async getMetrics(): Promise<Metrics> {
    const res = await fetch(`${API_BASE}/analytics/metrics`);
    if (!res.ok) throw new Error('Failed to fetch metrics');
    return res.json();
  },

  // Autonomous Autopilot Engine
  async getAutopilotConfig(): Promise<AutopilotConfig> {
    const res = await fetch(`${API_BASE}/autopilot/config`);
    if (!res.ok) throw new Error('Failed to fetch autopilot configuration');
    return res.json();
  },

  async updateAutopilotConfig(updates: Partial<AutopilotConfig>): Promise<AutopilotConfig> {
    const res = await fetch(`${API_BASE}/autopilot/config`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    });
    if (!res.ok) throw new Error('Failed to update autopilot configuration');
    return res.json();
  },

  async runAutopilotCycle(options?: {
    scrape_new?: boolean;
    process_existing_queue?: boolean;
    search_profile_id?: number | null;
    query_override?: string;
    source_override?: string;
    min_discover_score?: number;
    min_auto_apply_score?: number;
    max_jobs?: number;
    auto_submit?: boolean;
    headless?: boolean;
    require_full_qa_confidence?: boolean;
    ai_provider?: string;
    api_key?: string;
  }): Promise<{ summary: AutopilotRunSummary; jobs: Job[] }> {
    const res = await fetch(`${API_BASE}/autopilot/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(options || {}),
    });
    if (!res.ok) throw new Error('Failed to run autopilot cycle');
    return res.json();
  },

  async runAutopilotForJob(
    jobId: number,
    options?: {
      min_auto_apply_score?: number;
      auto_submit?: boolean;
      headless?: boolean;
      require_full_qa_confidence?: boolean;
      ai_provider?: string;
      api_key?: string;
    }
  ): Promise<{ result: AutopilotJobResult; job: Job }> {
    const res = await fetch(`${API_BASE}/autopilot/jobs/${jobId}/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(options || {}),
    });
    if (!res.ok) throw new Error('Failed to run autopilot on job');
    return res.json();
  },

  async answerJobQuestion(
    jobId: number,
    question: string,
    options?: string[]
  ): Promise<{ answer_item: AnsweredQuestion; answers: AnsweredQuestion[] }> {
    const res = await fetch(`${API_BASE}/autopilot/jobs/${jobId}/answer-question`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, options }),
    });
    if (!res.ok) throw new Error('Failed to generate answer for question');
    return res.json();
  },

  async testAutopilotEmail(payload: {
    imap_server?: string;
    imap_email?: string;
    imap_password?: string;
    save?: boolean;
  }): Promise<{ success: boolean; message: string; recent_code?: string | null }> {
    const res = await fetch(`${API_BASE}/autopilot/test-email`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error('Failed to test email reader');
    return res.json();
  },

  async submitSecurityCode(
    code: string,
    jobId?: number
  ): Promise<{ success: boolean; message: string }> {
    const res = await fetch(`${API_BASE}/autopilot/submit-security-code`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code, job_id: jobId }),
    });
    if (!res.ok) throw new Error('Failed to submit security code');
    return res.json();
  },

  // Health & Live Reload Sync
  async getHealth(): Promise<{ status: string; service: string; boot_id?: string }> {
    const res = await fetch(`${API_BASE}/health`, { cache: 'no-store' });
    if (!res.ok) throw new Error('Health check failed');
    return res.json();
  },

  // Isolated High-Signal Mode API
  highSignal: {
    async getConfig(): Promise<HighSignalConfig> {
      const res = await fetch(`${API_BASE}/high-signal/config`);
      if (!res.ok) throw new Error('Failed to load High-Signal config');
      return res.json();
    },

    async updateConfig(updates: Partial<HighSignalConfig>): Promise<HighSignalConfig> {
      const res = await fetch(`${API_BASE}/high-signal/config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updates),
      });
      if (!res.ok) throw new Error('Failed to save High-Signal config');
      return res.json();
    },

    async getPacing(): Promise<PacingStatus> {
      const res = await fetch(`${API_BASE}/high-signal/pacing`);
      if (!res.ok) throw new Error('Failed to fetch pacing status');
      return res.json();
    },

    async getProjects(): Promise<PortfolioProject[]> {
      const res = await fetch(`${API_BASE}/high-signal/projects`);
      if (!res.ok) throw new Error('Failed to fetch portfolio projects');
      return res.json();
    },

    async createProject(payload: Partial<PortfolioProject>): Promise<PortfolioProject> {
      const res = await fetch(`${API_BASE}/high-signal/projects`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Failed to create portfolio project');
      return res.json();
    },

    async updateProject(id: number, payload: Partial<PortfolioProject>): Promise<PortfolioProject> {
      const res = await fetch(`${API_BASE}/high-signal/projects/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Failed to update portfolio project');
      return res.json();
    },

    async deleteProject(id: number): Promise<void> {
      const res = await fetch(`${API_BASE}/high-signal/projects/${id}`, { method: 'DELETE' });
      if (!res.ok) throw new Error('Failed to delete portfolio project');
    },

    async seedStarterProjects(): Promise<PortfolioProject[]> {
      const res = await fetch(`${API_BASE}/high-signal/projects/seed-starters`, { method: 'POST' });
      if (!res.ok) throw new Error('Failed to seed starter builds');
      return res.json();
    },

    async getTargets(status?: string, tier?: string): Promise<HighSignalTarget[]> {
      const params = new URLSearchParams();
      if (status) params.append('status', status);
      if (tier) params.append('tier', tier);
      const res = await fetch(`${API_BASE}/high-signal/targets?${params.toString()}`);
      if (!res.ok) throw new Error('Failed to load High-Signal targets');
      return res.json();
    },

    async createTarget(payload: {
      title: string;
      company: string;
      location?: string;
      workplace_type?: string;
      url?: string;
      description?: string;
      posted_at?: string;
      notes?: string;
    }): Promise<HighSignalTarget> {
      const res = await fetch(`${API_BASE}/high-signal/targets`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Failed to add High-Signal target');
      return res.json();
    },

    async updateTarget(
      id: number,
      payload: { status?: string; notes?: string; force_over_cap?: boolean }
    ): Promise<HighSignalTarget> {
      const res = await fetch(`${API_BASE}/high-signal/targets/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || 'Failed to update High-Signal target');
      }
      return res.json();
    },

    async deleteTarget(id: number): Promise<void> {
      const res = await fetch(`${API_BASE}/high-signal/targets/${id}`, { method: 'DELETE' });
      if (!res.ok) throw new Error('Failed to delete High-Signal target');
    },

    async regenerateMaterials(id: number): Promise<HighSignalTarget> {
      const res = await fetch(`${API_BASE}/high-signal/targets/${id}/regenerate-materials`, { method: 'POST' });
      if (!res.ok) throw new Error('Failed to regenerate SWE materials');
      return res.json();
    },

    async promoteTarget(id: number): Promise<{ promoted: boolean; already_linked: boolean; job: Job; target: HighSignalTarget }> {
      const res = await fetch(`${API_BASE}/high-signal/targets/${id}/promote`, { method: 'POST' });
      if (!res.ok) throw new Error('Failed to promote target to Pipeline');
      return res.json();
    },

    async runCopilot(payload: { force_refresh?: boolean; query_override?: string } = {}): Promise<HighSignalCopilotSummary> {
      const res = await fetch(`${API_BASE}/high-signal/copilot/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Failed to run Quality-First Copilot');
      return res.json();
    },

    async getOutreach(status?: string, targetId?: number): Promise<OutreachTouchpoint[]> {
      const params = new URLSearchParams();
      if (status) params.append('status', status);
      if (targetId !== undefined) params.append('target_id', String(targetId));
      const res = await fetch(`${API_BASE}/high-signal/outreach?${params.toString()}`);
      if (!res.ok) throw new Error('Failed to load warm outreach touchpoints');
      return res.json();
    },

    async createOutreach(payload: {
      target_id: number;
      contact_name?: string;
      contact_role?: string;
      contact_url?: string;
      channel?: string;
      message_draft?: string;
      notes?: string;
    }): Promise<OutreachTouchpoint> {
      const res = await fetch(`${API_BASE}/high-signal/outreach`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Failed to create outreach touchpoint');
      return res.json();
    },

    async updateOutreach(id: number, payload: Partial<OutreachTouchpoint>): Promise<OutreachTouchpoint> {
      const res = await fetch(`${API_BASE}/high-signal/outreach/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Failed to update outreach touchpoint');
      return res.json();
    },

    async deleteOutreach(id: number): Promise<void> {
      const res = await fetch(`${API_BASE}/high-signal/outreach/${id}`, { method: 'DELETE' });
      if (!res.ok) throw new Error('Failed to delete outreach touchpoint');
    },

    async generateOutreachDraft(payload: {
      target_id: number;
      contact_role: string;
      contact_name?: string;
    }): Promise<{ draft: string; featured_project?: string | null }> {
      const res = await fetch(`${API_BASE}/high-signal/outreach/draft`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Failed to generate outreach draft');
      return res.json();
    },

    async getAnalytics(): Promise<HighSignalAnalytics> {
      const res = await fetch(`${API_BASE}/high-signal/analytics`);
      if (!res.ok) throw new Error('Failed to load High-Signal analytics');
      return res.json();
    },

    async verifySender(payload: { sender: string; company?: string }): Promise<RecruiterVerificationResult> {
      const res = await fetch(`${API_BASE}/high-signal/verify-sender`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || 'Failed to verify recruiter sender');
      }
      return res.json();
    },

    async getScamAudit(): Promise<PipelineScamAuditItem[]> {
      const res = await fetch(`${API_BASE}/high-signal/scam-audit`);
      if (!res.ok) throw new Error('Failed to run pipeline scam audit');
      return res.json();
    },
  },
};
