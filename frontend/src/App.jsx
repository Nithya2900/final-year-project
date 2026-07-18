import React, { useState, useEffect } from 'react';

const API_BASE_URL = 'http://localhost:8000/api';

export default function App() {
  // Authentication State
  const [token, setToken] = useState(localStorage.getItem('token') || '');
  const [user, setUser] = useState(null);
  const [authMode, setAuthMode] = useState('login'); // 'login' or 'register'
  const [usernameInput, setUsernameInput] = useState('');
  const [emailInput, setEmailInput] = useState('');
  const [passwordInput, setPasswordInput] = useState('');

  // Dashboard & Report State
  const [queryTitle, setQueryTitle] = useState('');
  const [queryDescription, setQueryDescription] = useState('');
  const [reports, setReports] = useState([]);
  const [currentReport, setCurrentReport] = useState(null);
  
  // App UX Flow States
  const [loading, setLoading] = useState(false);
  const [loadingStepIdx, setLoadingStepIdx] = useState(0);
  const [errorMessage, setErrorMessage] = useState('');
  const [pdfLoading, setPdfLoading] = useState(false);

  const loadingSteps = [
    "Normalizing descriptions & cleaning input text...",
    "Generating high-dimensional semantic embeddings via PatentSBERTa...",
    "Querying FAISS index for vector similarity matches...",
    "Retrieving overlapping prior art candidate documents...",
    "Initiating semantic evaluation with Gemini LLM...",
    "Computing novelty score and compiling report details..."
  ];

  // Load user profile and report history if token is present
  useEffect(() => {
    if (token) {
      localStorage.setItem('token', token);
      fetchUserProfile();
      fetchReports();
    } else {
      localStorage.removeItem('token');
      setUser(null);
      setReports([]);
    }
  }, [token]);

  // Loading Step Animator
  useEffect(() => {
    let interval;
    if (loading) {
      interval = setInterval(() => {
        setLoadingStepIdx((prev) => (prev < loadingSteps.length - 1 ? prev + 1 : prev));
      }, 2500);
    } else {
      setLoadingStepIdx(0);
    }
    return () => clearInterval(interval);
  }, [loading]);

  const fetchUserProfile = async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/auth/me`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (res.ok) {
        const data = await res.json();
        setUser(data);
      } else {
        // Token might have expired
        handleLogout();
      }
    } catch (e) {
      console.error("Failed to fetch user profile", e);
    }
  };

  const fetchReports = async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/patents/reports`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (res.ok) {
        const data = await res.json();
        setReports(data);
      }
    } catch (e) {
      console.error("Failed to fetch reports", e);
    }
  };

  const handleAuth = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    const endpoint = authMode === 'login' ? 'login' : 'register';
    
    try {
      let res;
      if (authMode === 'login') {
        // login uses OAuth2 form data
        const formData = new URLSearchParams();
        formData.append('username', usernameInput);
        formData.append('password', passwordInput);
        
        res = await fetch(`${API_BASE_URL}/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: formData.toString()
        });
      } else {
        // register uses JSON
        res = await fetch(`${API_BASE_URL}/auth/register`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            username: usernameInput,
            email: emailInput,
            password: passwordInput
          })
        });
      }

      const data = await res.json();
      if (res.ok) {
        setToken(data.access_token);
        // Reset forms
        setUsernameInput('');
        setEmailInput('');
        setPasswordInput('');
      } else {
        setErrorMessage(data.detail || 'Authentication failed. Please verify credentials.');
      }
    } catch (err) {
      setErrorMessage('Network error. Is the backend server running?');
    }
  };

  const handleLogout = () => {
    setToken('');
    setCurrentReport(null);
  };

  const handleCheckNovelty = async (e) => {
    e.preventDefault();
    if (!queryTitle || !queryDescription) {
      setErrorMessage('Please fill in both the title and description.');
      return;
    }

    setErrorMessage('');
    setLoading(true);
    setLoadingStepIdx(0);
    setCurrentReport(null);

    try {
      const res = await fetch(`${API_BASE_URL}/patents/check`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          title: queryTitle,
          description: queryDescription
        })
      });

      const data = await res.json();
      if (res.ok) {
        setCurrentReport(data);
        // Refresh history
        fetchReports();
        // Clear form
        setQueryTitle('');
        setQueryDescription('');
      } else {
        setErrorMessage(data.detail || 'Novelty search failed.');
      }
    } catch (err) {
      setErrorMessage('Network connection lost during calculation.');
    } finally {
      setLoading(false);
    }
  };

  const selectReport = async (reportId) => {
    setErrorMessage('');
    try {
      const res = await fetch(`${API_BASE_URL}/patents/reports/${reportId}`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (res.ok) {
        const data = await res.json();
        setCurrentReport(data);
      } else {
        setErrorMessage('Failed to load selected report.');
      }
    } catch (e) {
      setErrorMessage('Error fetching report details.');
    }
  };

  const downloadPdfReport = async (reportId, title) => {
    setErrorMessage('');
    setPdfLoading(true);
    try {
      const res = await fetch(`${API_BASE_URL}/patents/reports/${reportId}/pdf`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (res.ok) {
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        const safeTitle = title.replace(/[^a-z0-9]/gi, '_').toLowerCase();
        a.download = `patentai_report_${safeTitle}.pdf`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
      } else {
        setErrorMessage('Failed to download PDF report.');
      }
    } catch (e) {
      setErrorMessage('Error requesting PDF download.');
    } finally {
      setPdfLoading(false);
    }
  };

  // Render Auth Screen
  if (!token) {
    return (
      <div className="auth-wrapper">
        <div className="glass-panel auth-card animate-fade-in">
          <div className="auth-header">
            <div className="logo" style={{ justifyContent: 'center' }}>
              <div className="logo-icon">P</div>
              <span>PatentAI</span>
            </div>
            <h2>{authMode === 'login' ? 'Welcome Back' : 'Create Account'}</h2>
            <p>{authMode === 'login' ? 'Sign in to evaluate patent novelty' : 'Register to start analyzing inventions'}</p>
          </div>

          {errorMessage && (
            <div style={{ background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.3)', color: '#f87171', padding: '0.8rem', borderRadius: '8px', marginBottom: '1.5rem', fontSize: '0.9rem' }}>
              {errorMessage}
            </div>
          )}

          <form onSubmit={handleAuth}>
            <div className="form-group">
              <label className="form-label">Username or Email</label>
              <input 
                type="text" 
                className="form-input" 
                placeholder="Enter username"
                value={usernameInput}
                onChange={(e) => setUsernameInput(e.target.value)}
                required
              />
            </div>

            {authMode === 'register' && (
              <div className="form-group">
                <label className="form-label">Email Address</label>
                <input 
                  type="email" 
                  className="form-input" 
                  placeholder="Enter email"
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  required
                />
              </div>
            )}

            <div className="form-group" style={{ marginBottom: '2rem' }}>
              <label className="form-label">Password</label>
              <input 
                type="password" 
                className="form-input" 
                placeholder="Enter password"
                value={passwordInput}
                onChange={(e) => setPasswordInput(e.target.value)}
                required
              />
            </div>

            <button type="submit" className="btn btn-primary" style={{ width: '100%' }}>
              {authMode === 'login' ? 'Sign In' : 'Register'}
            </button>
          </form>

          <div className="auth-switch">
            {authMode === 'login' ? (
              <>Don't have an account? <span onClick={() => setAuthMode('register')}>Register</span></>
            ) : (
              <>Already have an account? <span onClick={() => setAuthMode('login')}>Sign In</span></>
            )}
          </div>
        </div>
      </div>
    );
  }

  // Render main application dashboard
  return (
    <div className="app-container">
      <header className="app-header">
        <div className="logo" onClick={() => setCurrentReport(null)} style={{ cursor: 'pointer' }}>
          <div className="logo-icon">P</div>
          <span>PatentAI Novelty Checker</span>
        </div>
        <div className="nav-user">
          {user && <span className="user-tag">{user.username}</span>}
          <button className="btn btn-secondary" style={{ padding: '0.5rem 1.2rem', fontSize: '0.9rem' }} onClick={handleLogout}>
            Logout
          </button>
        </div>
      </header>

      <main className="main-content">
        {errorMessage && (
          <div style={{ background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.3)', color: '#f87171', padding: '1rem', borderRadius: '10px', marginBottom: '2rem' }}>
            {errorMessage}
          </div>
        )}

        {/* LOADING SCREEN WITH DYNAMIC STEPS */}
        {loading && (
          <div className="glass-panel loading-container animate-fade-in">
            <div className="loading-spinner"></div>
            <h3 style={{ fontSize: '1.5rem', marginBottom: '0.5rem' }}>Analyzing Invention Idea</h3>
            <div className="loading-status">{loadingSteps[loadingStepIdx]}</div>
            
            <div className="pipeline-steps">
              {loadingSteps.map((step, idx) => (
                <div 
                  key={idx} 
                  className={`step-indicator ${idx === loadingStepIdx ? 'active' : idx < loadingStepIdx ? 'done' : ''}`}
                >
                  <div className="step-dot"></div>
                  <span>{step.substring(0, 42)}...</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* MAIN VIEWS */}
        {!loading && !currentReport && (
          <div className="dashboard-grid animate-fade-in">
            {/* Input Form */}
            <div className="glass-panel">
              <h2 style={{ fontSize: '1.8rem', marginBottom: '0.5rem' }}>Submit New Invention</h2>
              <p style={{ color: '--text-secondary', marginBottom: '2rem', fontSize: '0.95rem' }}>
                Enter the details of your concept. The system will perform semantic searches against our patent database and conduct a detailed originality assessment using Gemini.
              </p>

              <form onSubmit={handleCheckNovelty}>
                <div className="form-group">
                  <label className="form-label">Invention Title</label>
                  <input 
                    type="text" 
                    className="form-input" 
                    placeholder="e.g., A system for dynamic network routing..."
                    value={queryTitle}
                    onChange={(e) => setQueryTitle(e.target.value)}
                    required 
                  />
                </div>

                <div className="form-group" style={{ marginBottom: '2rem' }}>
                  <label className="form-label">Detailed Description / Abstract & Claims</label>
                  <textarea 
                    className="form-input" 
                    placeholder="Describe how the technology works, its core components, inputs, outputs, and what makes it unique..."
                    value={queryDescription}
                    onChange={(e) => setQueryDescription(e.target.value)}
                    required
                  ></textarea>
                </div>

                <button type="submit" className="btn btn-primary">
                  Analyze Originality
                </button>
              </form>
            </div>

            {/* History Panel */}
            <div className="glass-panel" style={{ height: 'fit-content' }}>
              <h3 style={{ fontSize: '1.3rem', marginBottom: '1.5rem' }}>Recent Novelty Checks</h3>
              {reports.length === 0 ? (
                <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', textAlign: 'center', padding: '2rem 0' }}>
                  No previous checks found.
                </p>
              ) : (
                <div className="history-list">
                  {reports.map((r) => {
                    const isHigh = r.novelty_score >= 80;
                    const isMed = r.novelty_score >= 50 && r.novelty_score < 80;
                    const badgeClass = isHigh ? 'badge-high' : isMed ? 'badge-med' : 'badge-low';
                    
                    return (
                      <div key={r.id} className="history-item" onClick={() => selectReport(r.id)}>
                        <div>
                          <div className="history-title">{r.invention_title}</div>
                          <div className="history-date">{new Date(r.created_at).toLocaleDateString()}</div>
                        </div>
                        <div className={`score-badge ${badgeClass}`}>
                          {r.novelty_score}%
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}

        {/* REPORT VIEW SCREEN */}
        {!loading && currentReport && (
          <div className="glass-panel animate-fade-in">
            <div className="report-header">
              <div className="score-display-wrapper">
                <div className="radial-gauge">
                  <svg className="gauge-svg">
                    <circle className="gauge-bg" cx="60" cy="60" r="50"></circle>
                    <circle 
                      className="gauge-fill" 
                      cx="60" 
                      cy="60" 
                      r="50"
                      strokeDasharray={2 * Math.PI * 50}
                      strokeDashoffset={(1 - currentReport.novelty_score / 100) * (2 * Math.PI * 50)}
                      style={{
                        stroke: currentReport.novelty_score >= 80 ? 'var(--success)' : 
                                currentReport.novelty_score >= 50 ? 'var(--warning)' : 'var(--danger)'
                      }}
                    ></circle>
                  </svg>
                  <div className="gauge-text">
                    {currentReport.novelty_score}%
                    <span className="gauge-label">Novelty</span>
                  </div>
                </div>
                <div className="report-title-area">
                  <h2>{currentReport.invention_title}</h2>
                  <p style={{ color: 'var(--text-secondary)', fontSize: '0.95rem', maxWidth: '700px' }}>
                    {currentReport.invention_description}
                  </p>
                </div>
              </div>
              <div style={{ display: 'flex', gap: '0.8rem', flexWrap: 'wrap' }}>
                <button 
                  className="btn btn-primary download-pdf-btn" 
                  onClick={() => downloadPdfReport(currentReport.id, currentReport.invention_title)}
                  disabled={pdfLoading}
                >
                  {pdfLoading ? 'Generating PDF...' : 'Download PDF Report'}
                </button>
                <button className="btn btn-secondary" onClick={() => setCurrentReport(null)}>
                  Back to Dashboard
                </button>
              </div>
            </div>

            {/* Key Findings */}
            <div className="report-section">
              <h3>Executive Findings</h3>
              <div style={{ background: 'rgba(255,255,255,0.02)', padding: '1.5rem', borderRadius: '12px', border: '1px solid var(--glass-border)', lineHeight: '1.6', color: 'var(--text-secondary)' }}>
                {currentReport.detailed_report.key_findings}
              </div>
            </div>

            {/* Similar Patents / Prior Art matches */}
            <div className="report-section">
              <h3>Prior Art Analysis</h3>
              {(!currentReport.detailed_report.similar_patents_analysis || currentReport.detailed_report.similar_patents_analysis.length === 0) ? (
                <p style={{ color: 'var(--text-muted)' }}>No highly similar patents detected in vector index.</p>
              ) : (
                <div className="prior-art-grid">
                  {currentReport.detailed_report.similar_patents_analysis.map((pat, idx) => (
                    <div key={idx} className="prior-art-card">
                      <div className="card-header-bar">
                        <h4 style={{ color: 'var(--accent-cyan)', fontSize: '1.1rem' }}>{pat.patent_id} - {pat.title || 'Prior Art'}</h4>
                        <span className={`score-badge ${pat.relevance_level === 'High' ? 'badge-low' : pat.relevance_level === 'Medium' ? 'badge-med' : 'badge-high'}`} style={{ fontSize: '0.8rem' }}>
                          {pat.relevance_level} Relevance
                        </span>
                      </div>
                      
                      <div className="card-details-box">
                        <div>
                          <div className="detail-label">
                            <span>⚡</span> Similarities
                          </div>
                          <div className="detail-text">{pat.similarities}</div>
                        </div>
                        <div>
                          <div className="detail-label">
                            <span>🔍</span> Differentiating Factors
                          </div>
                          <div className="detail-text">{pat.differences}</div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Recommendations */}
            <div className="report-section">
              <h3>Strategic Recommendations</h3>
              <ul className="recommendations-list">
                {currentReport.detailed_report.recommendations && currentReport.detailed_report.recommendations.map((rec, idx) => (
                  <li key={idx}>{rec}</li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
