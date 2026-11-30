import { useMemo, useState } from "react";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

const FIELD_DEFINITIONS = [
  { key: "product", label: "Product", type: "text" },
  { key: "manufacturer", label: "Manufacturer", type: "text" },
  { key: "temperature_min", label: "Minimum Temperature", unit: "°C" },
  { key: "temperature_max", label: "Maximum Temperature", unit: "°C" },
  { key: "pressure_operating", label: "Operating Pressure", unit: "bar" },
  { key: "pressure_design", label: "Design Pressure", unit: "bar" },
  { key: "flow_rate", label: "Flow Rate", unit: "m³/h" },
];

function formatConfidence(value) {
  if (typeof value !== "number" || Number.isNaN(value)) return "—";
  return `${Math.round(value * 100)}%`;
}

function valuesMatch(original, current) {
  if (original == null && (current == null || current === "")) return true;
  return String(original ?? "") === String(current ?? "");
}

function downloadFilename(response, fallback) {
  const disposition = response.headers.get("content-disposition") || "";
  const match = disposition.match(/filename="?([^";]+)"?/i);
  return match?.[1] || fallback;
}

function App() {
  const [selectedFile, setSelectedFile] = useState(null);
  const [templateFile, setTemplateFile] = useState(null);
  const [templateAnalysis, setTemplateAnalysis] = useState(null);
  const [templateDiagnostics, setTemplateDiagnostics] = useState(null);
  const [mapping, setMapping] = useState({});
  const [displayMode, setDisplayMode] = useState("preserve");
  const [result, setResult] = useState(null);
  const [editableData, setEditableData] = useState({});
  const [isProcessing, setIsProcessing] = useState(false);
  const [isAnalyzingTemplate, setIsAnalyzingTemplate] = useState(false);
  const [isDiagnosingTemplate, setIsDiagnosingTemplate] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [error, setError] = useState("");
  const [exportMessage, setExportMessage] = useState("");
  const [batchFiles, setBatchFiles] = useState([]);
  const [batchDocuments, setBatchDocuments] = useState([]);
  const [batchSummary, setBatchSummary] = useState(null);
  const [isBatchProcessing, setIsBatchProcessing] = useState(false);
  const [isBatchExporting, setIsBatchExporting] = useState(false);
  const [batchMessage, setBatchMessage] = useState("");

  const hasResult = Boolean(result);
  const hasCustomTemplate = Boolean(templateFile);
  const hasTemplateAnalysis = Boolean(templateAnalysis);

  const mappingComplete = useMemo(() => {
    if (!hasCustomTemplate) return true;
    if (!hasTemplateAnalysis) return false;
    return FIELD_DEFINITIONS.every((field) =>
      Boolean(String(mapping[field.key] || "").trim()),
    );
  }, [hasCustomTemplate, hasTemplateAnalysis, mapping]);

  const statusLabel = useMemo(() => {
    if (!result) return "Waiting for document";
    if (hasCustomTemplate && !hasTemplateAnalysis) return "Analyze Excel template";
    if (hasCustomTemplate && !mappingComplete) return "Review Excel mapping";
    if (templateDiagnostics?.error_count > 0) return "Fix template mapping";
    return result.status === "ready" ? "Ready for export" : "Review required";
  }, [
    result,
    hasCustomTemplate,
    hasTemplateAnalysis,
    mappingComplete,
    templateDiagnostics,
  ]);

  const evidenceCount = useMemo(() => {
    if (!result?.evidence) return 0;
    return FIELD_DEFINITIONS.filter((field) => result.evidence[field.key]).length;
  }, [result]);

  function handleFileChange(event) {
    const file = event.target.files?.[0] || null;
    setSelectedFile(file);
    setResult(null);
    setEditableData({});
    setTemplateDiagnostics(null);
    setError("");
    setExportMessage("");
  }

  function handleTemplateChange(event) {
    const file = event.target.files?.[0] || null;
    setTemplateFile(file);
    setTemplateAnalysis(null);
    setTemplateDiagnostics(null);
    setMapping({});
    setDisplayMode("preserve");
    setError("");
    setExportMessage("");
  }

  async function handleProcess() {
    if (!selectedFile) {
      setError("Please choose a PDF file first.");
      return;
    }

    setIsProcessing(true);
    setError("");
    setExportMessage("");

    const formData = new FormData();
    formData.append("file", selectedFile);

    try {
      const response = await fetch(`${API_BASE_URL}/api/process`, {
        method: "POST",
        body: formData,
      });
      const payload = await response.json();

      if (!response.ok) {
        throw new Error(payload.detail || "Document processing failed.");
      }

      setResult(payload);
      setEditableData(payload.data || {});
    } catch (requestError) {
      setError(requestError.message);
      setResult(null);
    } finally {
      setIsProcessing(false);
    }
  }

  async function handleAnalyzeTemplate() {
    if (!templateFile) {
      setError("Please choose an .xlsx template first.");
      return;
    }

    setIsAnalyzingTemplate(true);
    setTemplateDiagnostics(null);
    setError("");
    setExportMessage("");

    const formData = new FormData();
    formData.append("template", templateFile);

    try {
      const response = await fetch(`${API_BASE_URL}/api/template/analyze`, {
        method: "POST",
        body: formData,
      });
      const payload = await response.json();

      if (!response.ok) {
        throw new Error(payload.detail || "Excel template analysis failed.");
      }

      const suggestedMapping = {};
      FIELD_DEFINITIONS.forEach((field) => {
        suggestedMapping[field.key] = payload.suggestions?.[field.key]?.target || "";
      });

      setTemplateAnalysis(payload);
      setTemplateDiagnostics(null);
      setMapping(suggestedMapping);
    } catch (requestError) {
      setError(requestError.message);
      setTemplateAnalysis(null);
      setTemplateDiagnostics(null);
      setMapping({});
    } finally {
      setIsAnalyzingTemplate(false);
    }
  }

  function handleFieldChange(key, value) {
    setEditableData((current) => ({ ...current, [key]: value }));

    // When the main review panel is showing the batch reference document, keep
    // the batch payload in sync so the ZIP receives the user's latest edit.
    if (result?.filename && batchDocuments.length) {
      setBatchDocuments((current) =>
        current.map((document) =>
          document.filename === result.filename
            ? { ...document, data: { ...(document.data || {}), [key]: value } }
            : document,
        ),
      );
    }

    setTemplateDiagnostics(null);
    setExportMessage("");
    setBatchMessage("");
  }

  function handleMappingChange(key, value) {
    setMapping((current) => ({ ...current, [key]: value }));
    setTemplateDiagnostics(null);
    setExportMessage("");
  }

  async function handleDiagnoseTemplate() {
    if (!templateFile || !hasResult || !mappingComplete) {
      setError("Process the PDF, analyze the Excel template, and complete the mapping first.");
      return;
    }

    setIsDiagnosingTemplate(true);
    setError("");
    setExportMessage("");

    const formData = new FormData();
    formData.append("template", templateFile);
    formData.append("data_json", JSON.stringify(editableData));
    formData.append("mapping_json", JSON.stringify(mapping));

    try {
      const response = await fetch(`${API_BASE_URL}/api/template/diagnose`, {
        method: "POST",
        body: formData,
      });
      const payload = await response.json();

      if (!response.ok) {
        throw new Error(payload.detail || "Template diagnostics failed.");
      }

      setTemplateDiagnostics(payload);
    } catch (requestError) {
      setError(requestError.message);
      setTemplateDiagnostics(null);
    } finally {
      setIsDiagnosingTemplate(false);
    }
  }

  async function handleExport() {
    if (!hasResult) return;
    if (hasCustomTemplate && (!hasTemplateAnalysis || !mappingComplete)) {
      setError("Analyze the Excel template and complete all field mappings first.");
      return;
    }
    if (hasCustomTemplate && templateDiagnostics?.error_count > 0) {
      setError("Template diagnostics found a blocking mapping error. Fix it before export.");
      return;
    }

    setIsExporting(true);
    setError("");
    setExportMessage("");

    try {
      let response;
      let fallbackName = "completed_engineering_template.xlsx";

      if (hasCustomTemplate) {
        const formData = new FormData();
        formData.append("template", templateFile);
        formData.append("data_json", JSON.stringify(editableData));
        formData.append("mapping_json", JSON.stringify(mapping));
        formData.append("source_filename", result.filename || "vendor.pdf");
        formData.append("display_mode", displayMode);

        response = await fetch(`${API_BASE_URL}/api/export/custom`, {
          method: "POST",
          body: formData,
        });
        fallbackName = `completed_${templateFile.name}`;
      } else {
        response = await fetch(`${API_BASE_URL}/api/export`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            data: editableData,
            source_filename: result.filename,
          }),
        });
      }

      if (!response.ok) {
        let message = "Excel export failed.";
        try {
          const payload = await response.json();
          message = payload.detail || message;
        } catch {
          // Keep fallback message when the server returns non-JSON content.
        }
        throw new Error(message);
      }

      const workbookBlob = await response.blob();
      const downloadUrl = URL.createObjectURL(workbookBlob);
      const link = document.createElement("a");
      link.href = downloadUrl;
      link.download = downloadFilename(response, fallbackName);
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(downloadUrl);

      setExportMessage(
        hasCustomTemplate
          ? "Your Excel template was completed successfully."
          : "Excel file generated successfully with the starter template.",
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setIsExporting(false);
    }
  }

  function handleBatchFilesChange(event) {
    const files = Array.from(event.target.files || []);
    if (files.length > 20) {
      setError("Batch limit is 20 PDF files per run.");
      event.target.value = "";
      setBatchFiles([]);
      return;
    }
    setBatchFiles(files);
    setBatchDocuments([]);
    setBatchSummary(null);
    setBatchMessage("");
    setTemplateDiagnostics(null);
    setExportMessage("");
    setError("");
  }

  async function handleBatchProcess() {
    if (!batchFiles.length) {
      setError("Choose at least one PDF for the batch.");
      return;
    }

    setIsBatchProcessing(true);
    setBatchMessage("");
    setError("");

    const formData = new FormData();
    batchFiles.forEach((file) => formData.append("files", file));

    try {
      const response = await fetch(`${API_BASE_URL}/api/batch/process`, {
        method: "POST",
        body: formData,
      });
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.detail || "Batch processing failed.");
      }

      const processedDocuments = payload.documents || [];
      setBatchDocuments(processedDocuments);
      setBatchSummary({
        document_count: payload.document_count || 0,
        ready_count: payload.ready_count || 0,
        review_count: payload.review_count || 0,
        error_count: payload.error_count || 0,
      });

      // Batch mode must be able to continue without first using the single-PDF flow.
      // Use the first successfully processed document as the reference document for
      // mapping diagnostics and the main review panel. The complete batch remains
      // available below for per-document review and ZIP export.
      const referenceDocument = processedDocuments.find(
        (document) => document.status !== "error" && document.data,
      );
      if (referenceDocument) {
        setResult(referenceDocument);
        setEditableData(referenceDocument.data || {});
      }
    } catch (requestError) {
      setError(requestError.message);
      setBatchDocuments([]);
      setBatchSummary(null);
    } finally {
      setIsBatchProcessing(false);
    }
  }

  function handleBatchFieldChange(index, key, value) {
    const editedDocument = batchDocuments[index];
    setBatchDocuments((current) =>
      current.map((document, documentIndex) =>
        documentIndex === index
          ? { ...document, data: { ...(document.data || {}), [key]: value } }
          : document,
      ),
    );

    if (editedDocument?.filename && editedDocument.filename === result?.filename) {
      setEditableData((current) => ({ ...current, [key]: value }));
      setTemplateDiagnostics(null);
    }

    setBatchMessage("");
  }

  async function handleBatchExport() {
    if (!templateFile || !mappingComplete || !batchDocuments.length) {
      setError("Analyze the Excel template, complete the mapping, and process the batch first.");
      return;
    }
    if (!templateDiagnostics) {
      setError("Run Check Compatibility before generating the batch ZIP.");
      return;
    }
    if (templateDiagnostics.error_count > 0) {
      setError("Template diagnostics found a blocking issue. Fix it before batch export.");
      return;
    }

    setIsBatchExporting(true);
    setBatchMessage("");
    setError("");

    const formData = new FormData();
    formData.append("template", templateFile);
    formData.append("documents_json", JSON.stringify(batchDocuments));
    formData.append("mapping_json", JSON.stringify(mapping));
    formData.append("display_mode", displayMode);

    try {
      const response = await fetch(`${API_BASE_URL}/api/batch/export`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        let message = "Batch ZIP export failed.";
        try {
          const payload = await response.json();
          message = payload.detail || message;
        } catch {
          // Keep fallback when the server returns non-JSON content.
        }
        throw new Error(message);
      }

      const zipBlob = await response.blob();
      const downloadUrl = URL.createObjectURL(zipBlob);
      const link = document.createElement("a");
      link.href = downloadUrl;
      link.download = downloadFilename(response, "completed_vendor_batch.zip");
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(downloadUrl);
      setBatchMessage("Batch ZIP generated successfully.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setIsBatchExporting(false);
    }
  }

  function handleReset() {
    setSelectedFile(null);
    setTemplateFile(null);
    setTemplateAnalysis(null);
    setTemplateDiagnostics(null);
    setMapping({});
    setDisplayMode("preserve");
    setResult(null);
    setEditableData({});
    setError("");
    setExportMessage("");
    setBatchFiles([]);
    setBatchDocuments([]);
    setBatchSummary(null);
    setBatchMessage("");

    const pdfInput = document.getElementById("pdf-upload");
    const excelInput = document.getElementById("excel-upload");
    const batchInput = document.getElementById("batch-upload");
    if (pdfInput) pdfInput.value = "";
    if (excelInput) excelInput.value = "";
    if (batchInput) batchInput.value = "";
  }

  return (
    <main className="page-shell">
      <section className="hero">
        <div>
          <p className="eyebrow">DOCUMENT AUTOMATION DEMO</p>
          <h1>Vendor PDF → Your Excel Template</h1>
          <p className="hero-copy">
            Extract and verify engineering data, upload the customer&apos;s own
            Excel workbook, review the suggested field-to-cell mapping, and
            generate the completed template without rebuilding its layout.
          </p>
        </div>

        <div className="status-card">
          <span className={`status-dot ${hasResult ? result.status : ""}`} />
          <div>
            <span className="status-caption">Workflow status</span>
            <strong>{statusLabel}</strong>
          </div>
        </div>
      </section>

      <section className="workspace">
        <div className="setup-column">
          <div className="panel upload-panel">
            <div className="panel-heading">
              <span className="step-number">1</span>
              <div>
                <h2>Upload vendor PDF</h2>
                <p>Text PDFs and scanned PDFs are supported. Scans use local OCR.</p>
              </div>
            </div>

            <label className="drop-zone compact" htmlFor="pdf-upload">
              <input
                id="pdf-upload"
                type="file"
                accept=".pdf,application/pdf"
                onChange={handleFileChange}
              />
              <div className="upload-icon">PDF</div>
              <strong>{selectedFile ? selectedFile.name : "Choose a PDF document"}</strong>
              <span>
                {selectedFile
                  ? `${(selectedFile.size / 1024).toFixed(1)} KB`
                  : "Select a vendor datasheet"}
              </span>
            </label>

            <button
              className="primary-button"
              type="button"
              disabled={!selectedFile || isProcessing}
              onClick={handleProcess}
            >
              {isProcessing ? "Processing…" : "Process Document"}
            </button>
          </div>

          <div className="panel upload-panel batch-upload-panel">
            <div className="panel-heading">
              <span className="step-number">2</span>
              <div>
                <h2>Batch PDFs</h2>
                <p>Choose 2–20 vendor PDFs at once. Use this instead of step 1 for batch mode.</p>
              </div>
            </div>

            <label className="batch-upload-zone batch-upload-zone-main" htmlFor="batch-upload">
              <input
                id="batch-upload"
                type="file"
                accept=".pdf,application/pdf"
                multiple
                onChange={handleBatchFilesChange}
              />
              <div className="upload-icon batch-icon">PDF+</div>
              <strong>
                {batchFiles.length
                  ? `${batchFiles.length} PDF selected`
                  : "Choose multiple vendor PDFs"}
              </strong>
              <span>In the file picker, select both PDFs together. Maximum 20 files.</span>
              {batchFiles.length > 0 && (
                <small className="batch-file-preview">
                  {batchFiles.slice(0, 3).map((file) => file.name).join(" · ")}
                  {batchFiles.length > 3 ? ` · +${batchFiles.length - 3} more` : ""}
                </small>
              )}
            </label>

            <button
              className="primary-button"
              type="button"
              disabled={!batchFiles.length || isBatchProcessing}
              onClick={handleBatchProcess}
            >
              {isBatchProcessing ? "Processing batch…" : "Process Batch"}
            </button>

            {batchSummary && (
              <div className="batch-stats batch-stats-main">
                <span className="ready">{batchSummary.ready_count} ready</span>
                <span className="review">{batchSummary.review_count} review</span>
                <span className="error">{batchSummary.error_count} error</span>
              </div>
            )}
          </div>

          <div className="panel upload-panel template-panel">
            <div className="panel-heading">
              <span className="step-number">3</span>
              <div>
                <h2>Upload Excel template</h2>
                <p>Use the customer&apos;s existing .xlsx workbook. Formulas are protected.</p>
              </div>
            </div>

            <label className="drop-zone compact excel-zone" htmlFor="excel-upload">
              <input
                id="excel-upload"
                type="file"
                accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={handleTemplateChange}
              />
              <div className="upload-icon excel">XLSX</div>
              <strong>{templateFile ? templateFile.name : "Choose an Excel template"}</strong>
              <span>
                {templateFile
                  ? `${(templateFile.size / 1024).toFixed(1)} KB`
                  : "Optional: without one, the starter template is used"}
              </span>
            </label>

            <button
              className="secondary-button template-analyze-button"
              type="button"
              disabled={!templateFile || isAnalyzingTemplate}
              onClick={handleAnalyzeTemplate}
            >
              {isAnalyzingTemplate ? "Analyzing template…" : "Analyze Template"}
            </button>

            {templateAnalysis && (
              <div className="template-mini-summary">
                <strong>
                  {templateAnalysis.mapped_count}/{templateAnalysis.field_count} mappings suggested
                </strong>
                <span>
                  {templateAnalysis.sheets
                    .map((sheet) => `${sheet.name} (${sheet.last_column}${sheet.max_row})`)
                    .join(" · ")}
                </span>
              </div>
            )}
          </div>

          {error && <div className="error-box global-error">{error}</div>}
        </div>

        <div className="panel review-panel">
          <div className="panel-heading">
            <span className="step-number">4</span>
            <div>
              <h2>Review extracted data</h2>
              <p>Verify evidence, correct values, then review where each field will be written.</p>
            </div>
          </div>

          {!hasResult ? (
            <div className="empty-state">
              <div className="empty-icon">↗</div>
              <strong>No processed document yet</strong>
              <span>Upload one PDF, or use Batch PDFs to process multiple vendor files together.</span>
            </div>
          ) : (
            <>
              <div className="document-summary">
                <div>
                  <span>Document</span>
                  <strong>{result.filename}</strong>
                </div>
                <span className={`result-badge ${result.status}`}>
                  {result.status === "ready" ? "Ready" : "Review"}
                </span>
              </div>

              {result.extraction && (
                <div
                  className={`extraction-summary ${
                    result.extraction.ocr_used ? "ocr" : "native"
                  }`}
                >
                  <div>
                    <span className="traceability-title">Text extraction</span>
                    <strong>
                      {result.extraction.mode === "text"
                        ? "Native PDF text"
                        : result.extraction.mode === "mixed"
                          ? "Native text + OCR"
                          : "OCR (scanned PDF)"}
                    </strong>
                  </div>
                  <span className="extraction-note">
                    {result.extraction.ocr_used
                      ? `OCR used on ${result.extraction.ocr_pages.length}/${result.extraction.total_pages} page(s). Manual review recommended.`
                      : `${result.extraction.total_pages} page(s) read without OCR.`}
                  </span>
                </div>
              )}

              <div className="traceability-summary">
                <div>
                  <span className="traceability-title">Traceability</span>
                  <strong>
                    {evidenceCount}/{FIELD_DEFINITIONS.length} fields linked to source text
                  </strong>
                </div>
                <span className="traceability-note">
                  Expand a field to inspect how the value was found.
                </span>
              </div>

              <div className="fields-grid">
                {FIELD_DEFINITIONS.map((field) => {
                  const evidence = result.evidence?.[field.key];
                  const isEdited = !valuesMatch(
                    result.data?.[field.key],
                    editableData[field.key],
                  );
                  const evidenceStatus = evidence?.review_status || "unknown";

                  return (
                    <div className="field-card" key={field.key}>
                      <div className="field-heading-row">
                        <span className="field-label">{field.label}</span>
                        <div className="field-badges">
                          {isEdited && <span className="field-badge edited">Edited</span>}
                          {evidence && (
                            <span
                              className={`field-badge ${
                                evidenceStatus === "accepted" ? "accepted" : "review"
                              }`}
                            >
                              {formatConfidence(evidence.confidence)}
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="input-shell">
                        <input
                          aria-label={field.label}
                          type={field.type || "number"}
                          step="any"
                          value={editableData[field.key] ?? ""}
                          onChange={(event) =>
                            handleFieldChange(field.key, event.target.value)
                          }
                        />
                        {field.unit && <span className="field-unit">{field.unit}</span>}
                      </div>

                      {evidence ? (
                        <details className="evidence-details">
                          <summary>
                            <span>Source & confidence</span>
                            <span
                              className={`evidence-status ${
                                evidenceStatus === "accepted" ? "accepted" : "review"
                              }`}
                            >
                              {evidenceStatus === "accepted" ? "Accepted" : "Review"}
                            </span>
                          </summary>
                          <div className="evidence-content">
                            <div className="evidence-source">
                              “{evidence.source_text || "Source text unavailable"}”
                            </div>
                            <div className="evidence-meta">
                              {evidence.line_number && <span>Line {evidence.line_number}</span>}
                              {evidence.page && <span>Page {evidence.page}</span>}
                              {evidence.matched_label && (
                                <span>Label: {evidence.matched_label}</span>
                              )}
                              <span>Confidence: {formatConfidence(evidence.confidence)}</span>
                              {evidence.extractor && <span>Extractor: {evidence.extractor}</span>}
                            </div>
                          </div>
                        </details>
                      ) : (
                        <div className="evidence-missing">No source trace available for this field.</div>
                      )}
                    </div>
                  );
                })}
              </div>

              <div className="validation-block">
                <div>
                  <span className="validation-title">Validation</span>
                  <strong>
                    {result.validation?.length
                      ? `${result.validation.length} issue(s) require review`
                      : "No validation issues detected"}
                  </strong>
                </div>
                {result.validation?.length > 0 && (
                  <ul>
                    {result.validation.map((item, index) => (
                      <li key={`${item.field || "issue"}-${index}`}>
                        {item.message || JSON.stringify(item)}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {hasCustomTemplate && (
                <section className="mapping-section">
                  <div className="mapping-heading">
                    <div>
                      <span className="step-number small">4</span>
                      <div>
                        <h3>Map fields to your Excel template</h3>
                        <p>
                          Suggested cells are editable. Use <code>Sheet!A1</code> format.
                        </p>
                      </div>
                    </div>
                    <span className={`mapping-status ${mappingComplete ? "complete" : "incomplete"}`}>
                      {mappingComplete ? "Mapping complete" : "Mapping incomplete"}
                    </span>
                  </div>

                  {!hasTemplateAnalysis ? (
                    <div className="mapping-empty">
                      Analyze the uploaded template to generate mapping suggestions.
                    </div>
                  ) : (
                    <div className="mapping-grid">
                      {FIELD_DEFINITIONS.map((field) => {
                        const suggestion = templateAnalysis.suggestions?.[field.key];
                        return (
                          <div className="mapping-row" key={`map-${field.key}`}>
                            <div className="mapping-field">
                              <strong>{field.label}</strong>
                              <span>{field.key}</span>
                            </div>
                            <div className="mapping-target-wrap">
                              <input
                                aria-label={`${field.label} Excel target`}
                                value={mapping[field.key] || ""}
                                placeholder="'Sheet 1'!B4"
                                onChange={(event) =>
                                  handleMappingChange(field.key, event.target.value)
                                }
                              />
                              {suggestion && (
                                <div className="mapping-hint">
                                  <span>{formatConfidence(suggestion.confidence)} suggestion</span>
                                  <span>{suggestion.reason}</span>
                                </div>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  <div className="mapping-safety-note">
                    Formula cells are protected. This milestone supports .xlsx files; macro-enabled
                    workbooks are intentionally excluded for now.
                  </div>

                  <div className="diagnostics-toolbar">
                    <div>
                      <strong>Template diagnostics</strong>
                      <span>Check display risks before generating the workbook.</span>
                    </div>
                    <button
                      className="secondary-button diagnostics-button"
                      type="button"
                      disabled={!mappingComplete || isDiagnosingTemplate}
                      onClick={handleDiagnoseTemplate}
                    >
                      {isDiagnosingTemplate ? "Checking…" : "Check Compatibility"}
                    </button>
                  </div>

                  {templateDiagnostics && (
                    <div className={`diagnostics-panel ${templateDiagnostics.can_export ? "ok" : "blocked"}`}>
                      <div className="diagnostics-summary">
                        <div>
                          <span className="traceability-title">Template compatibility</span>
                          <strong>
                            {templateDiagnostics.error_count > 0
                              ? `${templateDiagnostics.error_count} blocking issue(s)`
                              : templateDiagnostics.warning_count > 0
                                ? `${templateDiagnostics.warning_count} display warning(s)`
                                : "No display issues detected"}
                          </strong>
                        </div>
                        <span>
                          {templateDiagnostics.safe_fix_count} safe display fix(es) available
                        </span>
                      </div>

                      {templateDiagnostics.issues?.length > 0 && (
                        <div className="diagnostics-list">
                          {templateDiagnostics.issues.map((issue, index) => {
                            const field = FIELD_DEFINITIONS.find((item) => item.key === issue.field);
                            return (
                              <div
                                className={`diagnostic-item ${issue.severity}`}
                                key={`${issue.field}-${issue.code}-${index}`}
                              >
                                <span className="diagnostic-severity">{issue.severity}</span>
                                <div>
                                  <strong>{field?.label || issue.field}</strong>
                                  <p>{issue.message}</p>
                                  {issue.fix_description && <small>{issue.fix_description}</small>}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}

                      <div className="display-mode-options">
                        <label className={displayMode === "preserve" ? "selected" : ""}>
                          <input
                            type="radio"
                            name="display-mode"
                            value="preserve"
                            checked={displayMode === "preserve"}
                            onChange={() => setDisplayMode("preserve")}
                          />
                          <span>
                            <strong>Preserve template exactly</strong>
                            <small>Only write mapped values. Keep the customer&apos;s formatting unchanged.</small>
                          </span>
                        </label>
                        <label className={displayMode === "safe" ? "selected" : ""}>
                          <input
                            type="radio"
                            name="display-mode"
                            value="safe"
                            checked={displayMode === "safe"}
                            onChange={() => setDisplayMode("safe")}
                          />
                          <span>
                            <strong>Fix display issues in output copy</strong>
                            <small>Widen mapped columns and preserve decimals only in the downloaded copy.</small>
                          </span>
                        </label>
                      </div>
                    </div>
                  )}
                </section>
              )}

              {batchDocuments.length > 0 && (
                <section className="batch-section">
                  <div className="batch-heading">
                    <div>
                      <span className="step-number small">5</span>
                      <div>
                        <h3>Batch review & export</h3>
                        <p>Review each document, then reuse the approved Excel mapping for the full batch.</p>
                      </div>
                    </div>
                    {batchSummary && (
                      <span className="batch-count-badge">
                        {batchSummary.document_count} document(s)
                      </span>
                    )}
                  </div>

                  {!hasCustomTemplate || !hasTemplateAnalysis || !mappingComplete ? (
                    <div className="batch-next-step-note">
                      <strong>Next:</strong> upload and analyze the Excel template, then review the suggested mapping above.
                    </div>
                  ) : null}

                  <div className="batch-document-list">
                    {batchDocuments.map((document, index) => (
                      <details
                        className={`batch-document ${document.status || "unknown"}`}
                        key={`${document.filename || "document"}-${index}`}
                        open={index === 0 && document.status !== "error"}
                      >
                        <summary>
                          <div>
                            <strong>{document.filename || `Document ${index + 1}`}</strong>
                            <span>
                              {document.error
                                ? document.error
                                : document.extraction?.ocr_used
                                  ? "OCR used — manual review recommended"
                                  : "Extracted from native PDF text"}
                            </span>
                          </div>
                          <span className={`batch-status ${document.status || "unknown"}`}>
                            {document.status || "unknown"}
                          </span>
                        </summary>

                        {document.status !== "error" && (
                          <div className="batch-fields-grid">
                            {FIELD_DEFINITIONS.map((field) => (
                              <label className="batch-field" key={`${index}-${field.key}`}>
                                <span>{field.label}</span>
                                <div className="input-shell small">
                                  <input
                                    aria-label={`${document.filename} ${field.label}`}
                                    type={field.type || "number"}
                                    step="any"
                                    value={document.data?.[field.key] ?? ""}
                                    onChange={(event) =>
                                      handleBatchFieldChange(index, field.key, event.target.value)
                                    }
                                  />
                                  {field.unit && <span className="field-unit">{field.unit}</span>}
                                </div>
                              </label>
                            ))}
                          </div>
                        )}
                      </details>
                    ))}
                  </div>

                  {batchMessage && <div className="success-box batch-success">{batchMessage}</div>}

                  <div className="batch-export-row">
                    <div>
                      <strong>One workbook per vendor</strong>
                      <span>
                        The ZIP also includes batch_manifest.csv. Failed documents are skipped.
                      </span>
                    </div>
                    <button
                      className="primary-button batch-export-button"
                      type="button"
                      disabled={
                        isBatchExporting ||
                        !hasCustomTemplate ||
                        !hasTemplateAnalysis ||
                        !mappingComplete ||
                        !templateDiagnostics ||
                        templateDiagnostics.error_count > 0
                      }
                      onClick={handleBatchExport}
                    >
                      {isBatchExporting ? "Generating ZIP…" : "Generate Batch ZIP"}
                    </button>
                  </div>
                </section>
              )}

              {exportMessage && <div className="success-box">{exportMessage}</div>}

              <div className="actions">
                <button
                  className="secondary-button"
                  type="button"
                  onClick={handleReset}
                  disabled={isExporting}
                >
                  Start Over
                </button>
                <button
                  className="primary-button"
                  type="button"
                  onClick={handleExport}
                  disabled={
                    isExporting ||
                    (hasCustomTemplate && !mappingComplete) ||
                    templateDiagnostics?.error_count > 0
                  }
                >
                  {isExporting
                    ? "Generating Excel…"
                    : hasCustomTemplate
                      ? "Generate Your Excel"
                      : "Generate Starter Excel"}
                </button>
              </div>
            </>
          )}
        </div>
      </section>

      <section className="architecture-strip">
        <div><strong>PDF</strong><span>Native text / OCR</span></div>
        <span className="arrow">→</span>
        <div><strong>Extract</strong><span>Validation + evidence</span></div>
        <span className="arrow">→</span>
        <div><strong>Template</strong><span>Analyze customer .xlsx</span></div>
        <span className="arrow">→</span>
        <div><strong>Map</strong><span>Canonical field → cell</span></div>
        <span className="arrow">→</span>
        <div><strong>Diagnose</strong><span>Display risks + safe fixes</span></div>
        <span className="arrow">→</span>
        <div><strong>Batch</strong><span>2–20 PDFs · one reviewed mapping</span></div>
        <span className="arrow">→</span>
        <div><strong>Export</strong><span>XLSX or vendor ZIP</span></div>
      </section>
    </main>
  );
}

export default App;
