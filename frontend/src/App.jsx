import React, { useState, useEffect, useRef } from 'react';
import './App.css';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';

// Inline SVGs (No emojis)
function TerminalIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="4 17 10 11 4 5" />
      <line x1="12" y1="19" x2="20" y2="19" />
    </svg>
  );
}

function GithubIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
      <path fillRule="evenodd" clipRule="evenodd" d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z" />
    </svg>
  );
}

function CopyIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <line x1="18" y1="6" x2="6" y2="18" />
      <line x1="6" y1="6" x2="18" y2="18" />
    </svg>
  );
}

function ExternalLinkIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
      <polyline points="15 3 21 3 21 9" />
      <line x1="10" y1="14" x2="21" y2="3" />
    </svg>
  );
}

function ShipIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polygon points="5 3 19 12 5 21 5 3" />
    </svg>
  );
}

function TrashIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="3 6 5 6 21 6" />
      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
      <line x1="10" y1="11" x2="10" y2="17" />
      <line x1="14" y1="11" x2="14" y2="17" />
    </svg>
  );
}

function SpinnerIcon() {
  return (
    <svg className="spinner-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 12a9 9 0 1 1-6.219-8.56" />
    </svg>
  );
}

function PlayIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor">
      <polygon points="5 3 19 12 5 21 5 3" />
    </svg>
  );
}

// Compute runnable container terminal command
function getRunCommandInfo(job) {
  if (!job || job.status !== 'success') return null;

  const tag = `reposhipp/${job.id.toLowerCase()}`;
  const parts = (job.repo_url || '').split('/').filter(Boolean);
  const rawName = parts[parts.length - 1]?.replace('.git', '') || 'app';
  const containerName = rawName.toLowerCase().replace(/[^a-z0-9_-]/g, '-');

  // Detect exposed port from final_dockerfile
  const portMatch = job.final_dockerfile?.match(/EXPOSE\s+(\d+)/i);
  let port = portMatch ? parseInt(portMatch[1], 10) : null;

  // Fallback to smoke_test inspection
  if (!port && job.smoke_test) {
    const smokePort = job.smoke_test.match(/(?:localhost|0\.0\.0\.0|127\.0\.0\.1|port)\s*[:=]?\s*(\d{2,5})/i);
    if (smokePort) {
      port = parseInt(smokePort[1], 10);
    }
  }

  // Common defaults based on stack
  if (!port && job.stack === 'node') {
    if (job.logs && /port 3000|localhost:3000/i.test(job.logs)) {
      port = 3000;
    }
  }

  if (port === 80) {
    return {
      command: `docker run -d --name ${containerName} -p 8080:80 ${tag}`,
      port: 80,
      hostPort: 8080,
      isWeb: true,
      tag,
      containerName,
      openUrl: 'http://localhost:8080',
    };
  }

  if (port) {
    return {
      command: `docker run -d --name ${containerName} -p ${port}:${port} ${tag}`,
      port: port,
      hostPort: port,
      isWeb: true,
      tag,
      containerName,
      openUrl: `http://localhost:${port}`,
    };
  }

  // CLI application
  return {
    command: `docker run --rm -it ${tag}`,
    port: null,
    hostPort: null,
    isWeb: false,
    tag,
    containerName,
    openUrl: null,
  };
}

export default function App() {
  const [repoUrl, setRepoUrl] = useState('');
  const [currentJobId, setCurrentJobId] = useState(null);
  const [currentJob, setCurrentJob] = useState(null);
  const [recentJobs, setRecentJobs] = useState([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [copiedDockerfile, setCopiedDockerfile] = useState(false);
  const [copiedCommand, setCopiedCommand] = useState(false);
  const [isDeletingContainer, setIsDeletingContainer] = useState(false);
  const [deleteNotice, setDeleteNotice] = useState(null);

  const logsContainerRef = useRef(null);

  // Auto-scroll logs to bottom whenever logs update
  useEffect(() => {
    if (logsContainerRef.current) {
      logsContainerRef.current.scrollTop = logsContainerRef.current.scrollHeight;
    }
  }, [currentJob?.logs]);

  // Fetch recent jobs list
  const fetchRecentJobs = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/jobs`);
      if (res.ok) {
        const data = await res.json();
        setRecentJobs(data);
        if (!currentJobId && data.length > 0) {
          setCurrentJobId(data[0].id);
          setCurrentJob(data[0]);
        }
      }
    } catch (err) {
      console.error('Failed to fetch recent jobs:', err);
    }
  };

  // Poll current job and recent jobs list every 2 seconds
  useEffect(() => {
    fetchRecentJobs();

    const interval = setInterval(async () => {
      fetchRecentJobs();

      if (currentJobId) {
        try {
          const res = await fetch(`${API_BASE}/api/jobs/${currentJobId}`);
          if (res.ok) {
            const data = await res.json();
            setCurrentJob(data);
          }
        } catch (err) {
          console.error('Polling error:', err);
        }
      }
    }, 2000);

    return () => clearInterval(interval);
  }, [currentJobId]);

  // Handle URL form submit
  const handleShipIt = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    const trimmedUrl = repoUrl.trim();

    if (!trimmedUrl) {
      setErrorMessage('Please enter a GitHub repository URL.');
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await fetch(`${API_BASE}/api/jobs`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_url: trimmedUrl }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || 'Failed to create job');
      }

      setCurrentJobId(data.id);
      setCurrentJob(data);
      setRepoUrl('');
      fetchRecentJobs();
    } catch (err) {
      setErrorMessage(err.message || 'Network error occurred');
    } finally {
      setIsSubmitting(false);
    }
  };

  // Handle Copy text helper with distinct feedback states
  const handleCopyText = (text, type) => {
    if (!text) return;
    navigator.clipboard.writeText(text);
    if (type === 'dockerfile') {
      setCopiedDockerfile(true);
      setTimeout(() => setCopiedDockerfile(false), 2000);
    } else if (type === 'command') {
      setCopiedCommand(true);
      setTimeout(() => setCopiedCommand(false), 2000);
    }
  };

  // Handle Stop and Delete container + image
  const handleDeleteContainer = async (jobId) => {
    if (!jobId || isDeletingContainer) return;
    const confirmDelete = window.confirm(
      "Are you sure you want to stop any running containers and delete the built Docker image for this job?"
    );
    if (!confirmDelete) return;

    setIsDeletingContainer(true);
    setDeleteNotice("Stopping containers and removing Docker image...");

    try {
      const res = await fetch(`${API_BASE}/api/jobs/${jobId}/container`, {
        method: 'DELETE',
      });
      const data = await res.json();
      if (res.ok) {
        setDeleteNotice(data.message || "Container and image removed successfully.");
        if (currentJobId === jobId) {
          setCurrentJob((prev) => (prev ? { ...prev, image_removed: true } : prev));
        }
        fetchRecentJobs();
      } else {
        setDeleteNotice(`Error: ${data.detail || 'Failed to remove image'}`);
      }
    } catch (err) {
      setDeleteNotice(`Network error: ${err.message}`);
    } finally {
      setIsDeletingContainer(false);
      setTimeout(() => setDeleteNotice(null), 4000);
    }
  };

  // Format short repo display name
  const getRepoDisplayName = (url) => {
    try {
      const clean = url.replace(/\/$/, '').replace(/\.git$/, '');
      const parts = clean.split('/');
      return parts.slice(-2).join('/');
    } catch {
      return url;
    }
  };

  return (
    <div className="app-wrapper">
      {/* Header */}
      <header className="app-header">
        <div className="brand-container">
          <div className="brand-logo-icon">
            <TerminalIcon />
          </div>
          <div>
            <div className="brand-title">
              RepoShip
              <span className="brand-version">v1.0</span>
            </div>
            <p className="brand-tagline">Autonomous multi-stack Dockerfile engine</p>
          </div>
        </div>

        <div className="header-status-pill">
          <span className="status-dot-active" />
          <span>Agent Engine Online</span>
        </div>
      </header>

      {/* Main Container */}
      <main className="app-container">
        {/* Left / Main Workspace */}
        <section className="main-content">
          {/* URL Input Bar */}
          <div className="input-card">
            <form onSubmit={handleShipIt} className="input-form">
              <div className="input-wrapper">
                <span className="input-icon">
                  <GithubIcon />
                </span>
                <input
                  type="text"
                  className="repo-input"
                  placeholder="https://github.com/owner/repository"
                  value={repoUrl}
                  onChange={(e) => setRepoUrl(e.target.value)}
                  disabled={isSubmitting}
                />
              </div>
              <button
                type="submit"
                className="btn-ship"
                disabled={isSubmitting || !repoUrl.trim()}
              >
                <ShipIcon />
                <span>{isSubmitting ? 'Queueing Build...' : 'Ship Build'}</span>
              </button>
            </form>
            {errorMessage && (
              <div className="form-error">
                <CloseIcon />
                <span>{errorMessage}</span>
              </div>
            )}
          </div>

          {/* Active Job View */}
          {currentJob ? (
            <div className="job-card">
              {/* Job Header */}
              <div className="job-header">
                <div className="job-repo-meta">
                  <a
                    href={currentJob.repo_url}
                    target="_blank"
                    rel="noreferrer"
                    className="job-repo-link"
                  >
                    <span>{getRepoDisplayName(currentJob.repo_url)}</span>
                    <ExternalLinkIcon />
                  </a>
                </div>
                <div className="job-badges">
                  {currentJob.stack && (
                    <span className="badge badge-stack">
                      {currentJob.stack.toUpperCase()}
                    </span>
                  )}
                  <span className={`badge badge-${currentJob.status}`}>
                    {currentJob.status}
                  </span>
                  {currentJob.status === 'success' && (
                    currentJob.image_removed ? (
                      <span className="badge badge-removed">
                        Image Deleted
                      </span>
                    ) : (
                      <button
                        onClick={() => handleDeleteContainer(currentJob.id)}
                        className="btn-delete-artifact"
                        disabled={isDeletingContainer}
                        title="Stop running container and delete Docker image to reclaim space"
                      >
                        <TrashIcon />
                        <span>{isDeletingContainer ? 'Removing...' : 'Delete Image & Container'}</span>
                      </button>
                    )
                  )}
                </div>
              </div>

              {deleteNotice && (
                <div className="delete-notice-banner">
                  <CheckIcon />
                  <span>{deleteNotice}</span>
                </div>
              )}

              {/* Attempts Timeline */}
              {currentJob.attempts && currentJob.attempts.length > 0 && (
                <div className="timeline-section">
                  <div className="section-label">Build Attempts Timeline</div>
                  <div className="timeline-items">
                    {currentJob.attempts.map((attempt) => {
                      const isBuilding =
                        attempt.build_ok === null ||
                        attempt.build_ok === undefined ||
                        (currentJob.status === 'running' &&
                          attempt.number === currentJob.attempts_used &&
                          !attempt.build_ok &&
                          !attempt.error_tail);

                      const isSuccess = attempt.build_ok === true;

                      return (
                        <div key={attempt.id || attempt.number} className="timeline-item">
                          <div className="timeline-item-header">
                            <span>Attempt {attempt.number}</span>
                            {isBuilding ? (
                              <span className="status-pill running">
                                <SpinnerIcon />
                                <span>Building...</span>
                              </span>
                            ) : isSuccess ? (
                              <span className="status-pill ok">
                                <CheckIcon />
                                <span>Build Succeeded</span>
                              </span>
                            ) : (
                              <span className="status-pill fail">
                                <CloseIcon />
                                <span>Build Failed</span>
                              </span>
                            )}
                          </div>
                          {!isBuilding && !isSuccess && attempt.error_tail && (
                            <pre className="timeline-error-box">
                              {attempt.error_tail}
                            </pre>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Success Result Card */}
              {currentJob.status === 'success' && (
                <div className="result-card">
                  <div className="section-label" style={{ color: '#34d399' }}>
                    Build & Verification Summary
                  </div>
                  <div className="result-grid">
                    <div className="metric-box">
                      <span className="metric-label">Image Size</span>
                      <span className="metric-val">{currentJob.image_size_mb || '0'} MB</span>
                    </div>
                    <div className="metric-box">
                      <span className="metric-label">Build Time</span>
                      <span className="metric-val">{currentJob.build_seconds || '0'}s</span>
                    </div>
                    <div className="metric-box">
                      <span className="metric-label">Attempts Used</span>
                      <span className="metric-val">{currentJob.attempts_used} / 3</span>
                    </div>
                    <div className="metric-box">
                      <span className="metric-label">Security Scan</span>
                      <span className="metric-val" style={{ fontSize: '0.9rem' }}>
                        {currentJob.vuln_critical === 'scanner not installed'
                          ? 'Scanner not installed'
                          : `Crit: ${currentJob.vuln_critical ?? 0} | High: ${currentJob.vuln_high ?? 0}`}
                      </span>
                    </div>
                  </div>

                  {currentJob.smoke_test && (
                    <div className="smoke-box">
                      <span className="metric-label">Smoke Test (6-Second Container Run)</span>
                      <pre>{currentJob.smoke_test}</pre>
                    </div>
                  )}
                </div>
              )}

              {/* Terminal Command to Run Container */}
              {(() => {
                if (currentJob.status !== 'success') return null;

                if (currentJob.image_removed) {
                  return (
                    <div className="run-command-card image-deleted-card">
                      <div className="run-command-header">
                        <div className="run-command-title-wrap" style={{ color: '#94a3b8' }}>
                          <TrashIcon />
                          <span className="code-title">Docker Image & Container Removed</span>
                        </div>
                      </div>
                      <div className="run-command-hint" style={{ color: '#94a3b8', fontSize: '0.82rem' }}>
                        <span>The built image and any running container for this build were deleted to free disk space. Click <strong>Ship Build</strong> above if you ever want to rebuild it.</span>
                      </div>
                    </div>
                  );
                }

                const runInfo = getRunCommandInfo(currentJob);
                if (!runInfo) return null;
                return (
                  <div className="run-command-card">
                    <div className="run-command-header">
                      <div className="run-command-title-wrap">
                        <TerminalIcon />
                        <span className="code-title">Run Container in Terminal</span>
                      </div>
                      <div className="run-command-header-actions">
                        <button
                          onClick={() => handleCopyText(runInfo.command, 'command')}
                          className="btn-copy"
                        >
                          {copiedCommand ? <CheckIcon /> : <CopyIcon />}
                          <span>{copiedCommand ? 'Copied' : 'Copy Command'}</span>
                        </button>
                        <button
                          onClick={() => handleDeleteContainer(currentJob.id)}
                          className="btn-delete-artifact"
                          disabled={isDeletingContainer}
                          title="Stop container and delete Docker image"
                        >
                          <TrashIcon />
                          <span>{isDeletingContainer ? 'Removing...' : 'Delete Image'}</span>
                        </button>
                      </div>
                    </div>

                    <div className="command-terminal-box">
                      <code>{runInfo.command}</code>
                    </div>

                    <div className="run-command-footer">
                      {runInfo.isWeb ? (
                        <div className="run-command-hint">
                          <span className="hint-label">Web Service Exposed:</span>
                          <a
                            href={runInfo.openUrl}
                            target="_blank"
                            rel="noreferrer"
                            className="hint-link"
                          >
                            {runInfo.openUrl}
                            <ExternalLinkIcon />
                          </a>
                        </div>
                      ) : (
                        <div className="run-command-hint">
                          <span className="hint-label">CLI Mode:</span>
                          <span>Runs interactively with terminal input attached.</span>
                        </div>
                      )}
                      <div className="run-command-subhints">
                        <span>Stop: <code>docker stop {runInfo.containerName}</code></span>
                        <span>Logs: <code>docker logs -f {runInfo.containerName}</code></span>
                      </div>
                    </div>
                  </div>
                );
              })()}

              {/* Final Dockerfile Code Box */}
              {currentJob.final_dockerfile && (
                <div className="dockerfile-card">
                  <div className="code-header">
                    <span className="code-title">Generated Dockerfile</span>
                    <button
                      onClick={() => handleCopyText(currentJob.final_dockerfile, 'dockerfile')}
                      className="btn-copy"
                    >
                      {copiedDockerfile ? <CheckIcon /> : <CopyIcon />}
                      <span>{copiedDockerfile ? 'Copied' : 'Copy Dockerfile'}</span>
                    </button>
                  </div>
                  <pre className="code-pre">{currentJob.final_dockerfile}</pre>
                </div>
              )}

              {/* Live Streaming Logs Box */}
              <div className="terminal-box">
                <div className="terminal-header">
                  <div className="terminal-title-wrap">
                    <span className="terminal-dot" />
                    <span className="terminal-title">Agent Logs</span>
                  </div>
                  <span className="terminal-status-hint">
                    {currentJob.status === 'running' ? 'Streaming live (polling 2s)...' : 'Finished'}
                  </span>
                </div>
                <div className="terminal-body" ref={logsContainerRef}>
                  {currentJob.logs || 'Waiting for agent to initialize...'}
                </div>
              </div>
            </div>
          ) : (
            <div className="job-card">
              <div className="empty-state">
                <p>Paste a public GitHub repository URL above and click <strong>Ship Build</strong> to generate an optimized Dockerfile, build it locally, and run smoke tests.</p>
              </div>
            </div>
          )}
        </section>

        {/* Right Sidebar: Recent Jobs */}
        <aside className="sidebar-content">
          <div className="recent-card">
            <div className="section-label">Recent Jobs</div>
            {recentJobs.length === 0 ? (
              <div className="empty-state">No jobs yet</div>
            ) : (
              <div className="recent-list">
                {recentJobs.map((job) => (
                  <div
                    key={job.id}
                    className={`recent-item ${currentJobId === job.id ? 'active' : ''}`}
                    onClick={() => {
                      setCurrentJobId(job.id);
                      setCurrentJob(job);
                    }}
                  >
                    <span className="recent-repo-name">
                      {getRepoDisplayName(job.repo_url)}
                    </span>
                    <div className="recent-meta">
                      <span className={`badge badge-${job.status}`}>
                        {job.status}
                      </span>
                      <span>{job.stack ? job.stack.toUpperCase() : 'DETECTING'}</span>
                      {job.status === 'success' && (
                        job.image_removed ? (
                          <span className="recent-deleted-tag">removed</span>
                        ) : (
                          <button
                            className="btn-recent-delete"
                            title="Delete container & image"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDeleteContainer(job.id);
                            }}
                          >
                            <TrashIcon />
                          </button>
                        )
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}
