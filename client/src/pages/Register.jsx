import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faUser, faEnvelope, faLock, faCalendar, faUserPlus, faShieldAlt } from '@fortawesome/free-solid-svg-icons';

import { useAuth } from '../contexts/AuthContext';

const Register = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { signUp, verifyOTP, resendOTP, error, loading } = useAuth();
  const [step, setStep] = useState(location.state?.verifyEmail ? 'verify' : 'register');
  const [pendingEmail, setPendingEmail] = useState(location.state?.verifyEmail || '');
  const [otp, setOtp] = useState('');
  const [statusMessage, setStatusMessage] = useState(location.state?.message || '');
  const [statusIsWarning, setStatusIsWarning] = useState(false);
  const [formData, setFormData] = useState({
    name: '',
    email: '',
    password: '',
    confirmPassword: '',
    age: ''
  });
  const [isLoading, setIsLoading] = useState(false);

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setFormData(prev => ({
      ...prev,
      [name]: value
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (formData.password !== formData.confirmPassword) {
      alert('Passwords do not match!');
      return;
    }

    if (parseInt(formData.age) < 17 || parseInt(formData.age) > 45) {
      alert('Age must be between 17 and 45 years.');
      return;
    }

    setIsLoading(true);
    setStatusMessage('');

    try {
      const result = await signUp(formData.email, formData.password, {
        name: formData.name,
        age: parseInt(formData.age),
        confirmPassword: formData.confirmPassword
      });

      if (result.success && result.requiresVerification) {
        setPendingEmail(result.email || formData.email);
        setStatusMessage(result.message || 'Verification code sent to your email.');
        setStatusIsWarning(result.emailSent === false);
        setStep('verify');
      } else if (result.success) {
        alert('Registration successful! You are now logged in.');
        navigate('/');
      } else {
        alert(result.error || 'Registration failed');
      }
    } catch (error) {
      console.error('Registration error:', error);
      alert(error.message || 'Registration failed');
    } finally {
      setIsLoading(false);
    }
  };

  const handleVerifyOTP = async (e) => {
    e.preventDefault();
    const cleaned = otp.trim();
    if (!/^\d{6}$/.test(cleaned)) {
      alert('Please enter the 6-digit verification code sent to your email.');
      return;
    }

    setIsLoading(true);
    try {
      const result = await verifyOTP(pendingEmail, cleaned);
      if (result.success) {
        alert('Email verified! You are now logged in.');
        navigate('/');
      } else {
        alert(result.error || 'Invalid or expired verification code.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleResendOTP = async () => {
    setIsLoading(true);
    try {
      const result = await resendOTP(pendingEmail);
      if (result.success) {
        setStatusMessage(result.message || 'A new verification code has been sent.');
        setStatusIsWarning(false);
      } else {
        alert(result.error || 'Failed to resend code.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  if (step === 'verify') {
    return (
      <div className="health-form-container">
        <div className="form-header">
          <h1>
            <FontAwesomeIcon icon={faShieldAlt} /> Verify Your Email
          </h1>
          <p>Enter the 6-digit code sent to <strong>{pendingEmail}</strong></p>
        </div>

        <div className="form-content">
          <form onSubmit={handleVerifyOTP} className="health-form">
            <div className="form-section">
              <div className="form-group">
                <label htmlFor="otp">Verification Code (OTP)</label>
                <div className="input-icon">
                  <FontAwesomeIcon icon={faShieldAlt} />
                  <input
                    type="text"
                    id="otp"
                    name="otp"
                    inputMode="numeric"
                    maxLength="6"
                    value={otp}
                    onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    required
                    placeholder="Enter 6-digit code"
                  />
                </div>
              </div>
            </div>

            {statusMessage && (
              <div style={{ marginBottom: '1rem', color: statusIsWarning ? '#b45309' : '#0f766e', fontWeight: '500' }}>
                {statusMessage}
              </div>
            )}

            {error && (
              <div className="error-message">
                {error}
              </div>
            )}

            <div className="form-actions">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleResendOTP}
                disabled={isLoading || loading}
              >
                Resend Code
              </button>
              <button type="submit" className="btn btn-primary" disabled={isLoading || loading}>
                {isLoading ? 'Verifying...' : 'Verify Email'}
              </button>
            </div>

            <div className="auth-link">
              <p>
                Wrong email?{' '}
                <button
                  type="button"
                  onClick={() => { setStep('register'); setOtp(''); setStatusMessage(''); }}
                  style={{ background: 'none', border: 'none', color: 'var(--primary)', cursor: 'pointer', textDecoration: 'underline', padding: 0 }}
                >
                  Go back
                </button>
              </p>
            </div>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="health-form-container">
      <div className="form-header">
        <h1>
          <FontAwesomeIcon icon={faUserPlus} /> Register for HALO
        </h1>
        <p>Create your healthcare account</p>
      </div>

      <div className="form-content">
        <form onSubmit={handleSubmit} className="health-form">
          <div className="form-section">
            <div className="form-grid">
              <div className="form-group">
                <label htmlFor="name">Full Name</label>
                <div className="input-icon">
                  <FontAwesomeIcon icon={faUser} />
                  <input 
                    type="text" 
                    id="name" 
                    name="name" 
                    value={formData.name}
                    onChange={handleInputChange}
                    required 
                    placeholder="Enter your full name"
                  />
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="email">Email Address</label>
                <div className="input-icon">
                  <FontAwesomeIcon icon={faEnvelope} />
                  <input 
                    type="email" 
                    id="email" 
                    name="email" 
                    value={formData.email}
                    onChange={handleInputChange}
                    required 
                    placeholder="Enter your email"
                  />
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="age">Age</label>
                <div className="input-icon">
                  <FontAwesomeIcon icon={faCalendar} />
                  <input 
                    type="number" 
                    id="age" 
                    name="age" 
                    value={formData.age}
                    onChange={handleInputChange}
                    required 
                    min="1"
                    max="120"
                    placeholder="Enter your age"
                  />
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="password">Password</label>
                <div className="input-icon">
                  <FontAwesomeIcon icon={faLock} />
                  <input 
                    type="password" 
                    id="password" 
                    name="password" 
                    value={formData.password}
                    onChange={handleInputChange}
                    required 
                    minLength="8"
                    placeholder="Min 8 chars (Aa1!)"
                  />
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="confirmPassword">Confirm Password</label>
                <div className="input-icon">
                  <FontAwesomeIcon icon={faLock} />
                  <input 
                    type="password" 
                    id="confirmPassword" 
                    name="confirmPassword" 
                    value={formData.confirmPassword}
                    onChange={handleInputChange}
                    required 
                    minLength="8"
                    placeholder="Confirm your password"
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="form-actions">
            <Link to="/" className="btn btn-secondary">
              Cancel
            </Link>
            <button type="submit" className="btn btn-primary" disabled={isLoading || loading}>
              {isLoading ? 'Creating Account...' : 'Register'}
            </button>
          </div>

          {error && (
            <div className="error-message">
              {error}
            </div>
          )}

          <div className="auth-link">
            <p>
              Already have an account? <Link to="/login">Login here</Link>
            </p>
          </div>
        </form>
      </div>
    </div>
  );
};

export default Register;
