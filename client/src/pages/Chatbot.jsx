import { api } from "../services/api";
import DOMPurify from "dompurify";
import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useLanguage } from "../contexts/LanguageContext";
import "../styles/chatbot.css";

const Chatbot = () => {
  const navigate = useNavigate();
  const { t, currentLanguage } = useLanguage();
  const [symptomInput, setSymptomInput] = useState("");
  const [selectedSymptoms, setSelectedSymptoms] = useState([]);
  const [requestError, setRequestError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [diagnosisResult, setDiagnosisResult] = useState("");

  // Get translated symptoms
  const getCommonSymptoms = () => [
    t("headache"),
    t("fever"),
    t("cough"),
    t("fatigue"),
    t("nausea"),
    t("soreThroat"),
    t("shortnessBreath"),
    t("chestPain"),
    t("diarrhea"),
    t("dizziness"),
    t("lossSmell"),
    t("lossTaste"),
    t("runnyNose"),
    t("sneezing"),
    t("musclePain"),
    t("backPain"),
  ];

  const addSymptom = () => {
    if (
      symptomInput.trim() &&
      !selectedSymptoms.includes(symptomInput.trim())
    ) {
      setSelectedSymptoms([...selectedSymptoms, symptomInput.trim()]);
      setSymptomInput("");
    }
  };

  const addPredefinedSymptom = (symptom) => {
    if (!selectedSymptoms.includes(symptom)) {
      setSelectedSymptoms([...selectedSymptoms, symptom]);
    }
  };

  const removeSymptom = (symptomToRemove) => {
    setSelectedSymptoms(
      selectedSymptoms.filter((symptom) => symptom !== symptomToRemove),
    );
  };

  const clearSymptoms = () => {
    setSelectedSymptoms([]);
    setDiagnosisResult("");
    setRequestError("");
  };

  const getDiagnosis = async () => {
    if (selectedSymptoms.length === 0) {
      alert(t("selectAtLeastOne"));
      return;
    }

    if (isLoading) return;
    setIsLoading(true);
    setDiagnosisResult("");
    setRequestError("");

    try {
      const { data } = await api.post("/ai/diagnosis", {
        symptoms: selectedSymptoms.join(", "),
        language: currentLanguage,
      });
      setDiagnosisResult(
        DOMPurify.sanitize(data.response, {
          ALLOWED_TAGS: [
            "p",
            "div",
            "br",
            "ol",
            "ul",
            "li",
            "b",
            "strong",
            "h2",
            "h3",
            "hr",
          ],
          ALLOWED_ATTR: [],
        }),
      );
    } catch (error) {
      setRequestError(
        error.code === "ECONNABORTED" || error.response?.status === 504
          ? "Gemini took too long. Try again."
          : error.response?.data?.error ||
              (error.response
                ? t("diagnosisFailed")
                : "Cannot reach the HALO server."),
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyPress = (e) => {
    if (e.key === "Enter") {
      addSymptom();
    }
  };

  return (
    <div className="chatbot-container">
      {/* Header */}
      <header className="chatbot-header">
        <div className="header-content">
          <div className="symptom-ai-badge">🩺 {t("symptomAI")}</div>
          <button
            onClick={() => navigate("/doctor")}
            className="contact-doctor-btn"
          >
            👨‍⚕️ {t("contactDoctor")}
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="chatbot-main">
        <div className="chatbot-card fade-in">
          <h2 className="custom-heading">{t("enterSymptoms")}</h2>

          {/* Symptom Input */}
          <div className="symptom-input-section">
            <input
              type="text"
              placeholder={t("typeSymptom")}
              className="symptom-input"
              value={symptomInput}
              onChange={(e) => setSymptomInput(e.target.value)}
              onKeyPress={handleKeyPress}
            />
            <button onClick={addSymptom} className="add-btn">
              ➕ {t("addSymptom")}
            </button>
          </div>

          {/* Common Symptoms */}
          <div className="common-symptoms-section">
            <h3 className="common-symptoms-title">{t("commonSymptoms")}</h3>
            <div className="symptoms-grid">
              {getCommonSymptoms().map((symptom, index) => (
                <button
                  key={index}
                  onClick={() => addPredefinedSymptom(symptom)}
                  className="symptom-tag"
                >
                  {symptom}
                </button>
              ))}
            </div>
          </div>

          {/* Selected Symptoms */}
          <div className="selected-symptoms-section">
            <h3 className="selected-symptoms-title">{t("selectedSymptoms")}</h3>
            <div className="selected-symptoms-container">
              <div className="selected-symptoms">
                {selectedSymptoms.map((symptom, index) => (
                  <div key={index} className="selected-symptom-tag">
                    {symptom}
                    <button
                      onClick={() => removeSymptom(symptom)}
                      className="remove-symptom"
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
              {selectedSymptoms.length === 0 && (
                <p className="no-symptoms-text">{t("noSymptomsSelected")}</p>
              )}
            </div>
          </div>

          {/* Action Buttons */}
          <div className="action-buttons">
            <button
              disabled={isLoading}
              onClick={clearSymptoms}
              className="clear-btn"
            >
              🗑️ {t("clearAll")}
            </button>
            <button
              disabled={isLoading}
              onClick={getDiagnosis}
              className="diagnose-btn"
            >
              🔍 {t("getDiagnosis")}
            </button>
          </div>

          {requestError && (
            <p className="diagnosis-error" role="alert">
              {requestError}
            </p>
          )}
          <div className={`loading-container ${!isLoading ? "hidden" : ""}`}>
            <div className="loader"></div>
            <p className="loading-text">{t("analyzingSymptoms")}</p>
          </div>

          {/* Diagnosis Output */}
          <div
            className={`diagnosis-result ${!diagnosisResult ? "hidden" : "show"}`}
            dangerouslySetInnerHTML={{ __html: diagnosisResult }}
          />
        </div>
      </main>
    </div>
  );
};

export default Chatbot;
