"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AnalysisRun,
  ApiError,
  AuditEvent,
  DocumentRecord,
  Extraction,
  Finding,
  InvoiceCase,
  LocalSession,
  PurchaseOrder,
  ReconciliationRun,
  ReviewStatus,
  UploadTarget,
  ValidationRun,
  Vendor,
  apiRequest,
} from "@/lib/finguard";

type InvoiceLineDraft = {
  line_number: number;
  item_code: string;
  description: string;
  quantity: string;
  unit_price: string;
  amount: string;
};

type DetailState = {
  extraction: Extraction | null;
  validation: ValidationRun | null;
  reconciliation: ReconciliationRun | null;
  analyses: AnalysisRun[];
  review: ReviewStatus | null;
  audit: AuditEvent[];
  downloadUrl: string | null;
};

const SESSION_KEY = "finguard.local-session";
const EXTRACTION_FIELDS = [
  ["document_type", "Document type"],
  ["document_number", "Invoice number"],
  ["document_date", "Invoice date"],
  ["vendor_name", "Supplier"],
  ["vendor_gstin", "Supplier GSTIN"],
  ["purchase_order_number", "Purchase order"],
  ["currency", "Currency"],
  ["subtotal", "Subtotal"],
  ["tax_amount", "Tax amount"],
  ["cgst_amount", "CGST"],
  ["sgst_amount", "SGST"],
  ["igst_amount", "IGST"],
  ["cess_amount", "Cess"],
  ["total_amount", "Invoice total"],
] as const;

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return error instanceof Error ? error.message : "Something went wrong. Try again.";
}

function money(value: unknown): string {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(amount);
}

function dateLabel(value: string | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

function shortId(value: string): string {
  return `${value.slice(0, 8)}…${value.slice(-4)}`;
}

function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: string }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

function Icon({ name, size = 18 }: { name: string; size?: number }) {
  const paths: Record<string, string> = {
    grid: "M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z",
    file: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M8 13h8 M8 17h8",
    shield: "M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11z M9 12l2 2 4-4",
    clock: "M12 8v4l3 2 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0z",
    plus: "M12 5v14 M5 12h14",
    search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16z M21 21l-4.3-4.3",
    upload: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4 M17 8l-5-5-5 5 M12 3v12",
    arrow: "M5 12h14 M12 5l7 7-7 7",
    check: "M20 6 9 17l-5-5",
    settings: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.5 2.6-.2-.1a1.7 1.7 0 0 0-1.9.1l-.2.1h-3l-.1-.2a1.7 1.7 0 0 0-1.6-1.1h-.2l-.2.1-2.6-1.5.1-.2a1.7 1.7 0 0 0-.1-1.9l-.1-.2v-3l.2-.1a1.7 1.7 0 0 0 1.1-1.6v-.2l-.1-.2 1.5-2.6.2.1a1.7 1.7 0 0 0 1.9-.1l.2-.1h3l.1.2a1.7 1.7 0 0 0 1.6 1.1h.2l.2-.1 2.6 1.5-.1.2a1.7 1.7 0 0 0 .1 1.9l.1.2v3z",
  };
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name] ?? paths.file} />
    </svg>
  );
}

function emptyDetail(): DetailState {
  return {
    extraction: null,
    validation: null,
    reconciliation: null,
    analyses: [],
    review: null,
    audit: [],
    downloadUrl: null,
  };
}

export default function Workbench() {
  const [session, setSession] = useState<LocalSession | null>(null);
  const [sessionReady, setSessionReady] = useState(false);
  const [userId, setUserId] = useState("");
  const [tenantId, setTenantId] = useState("");
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [cases, setCases] = useState<InvoiceCase[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrder[]>([]);
  const [reviews, setReviews] = useState<Record<string, ReviewStatus["state"]>>({});
  const [selectedCaseId, setSelectedCaseId] = useState("");
  const [selectedDocumentId, setSelectedDocumentId] = useState("");
  const [detail, setDetail] = useState<DetailState>(emptyDetail);
  const [fieldEdits, setFieldEdits] = useState<Record<string, string>>({});
  const [invoiceLines, setInvoiceLines] = useState<InvoiceLineDraft[]>([]);
  const [selectedPoId, setSelectedPoId] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [vendorName, setVendorName] = useState("");
  const [vendorGstin, setVendorGstin] = useState("");
  const [caseVendorId, setCaseVendorId] = useState("");
  const [poNumber, setPoNumber] = useState("");
  const [poDescription, setPoDescription] = useState("Industrial supplies");
  const [poQuantity, setPoQuantity] = useState("1");
  const [poUnitPrice, setPoUnitPrice] = useState("");
  const [decisionReason, setDecisionReason] = useState("");
  const [analysisNotes, setAnalysisNotes] = useState("");
  const [globalError, setGlobalError] = useState("");
  const [workspaceError, setWorkspaceError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [dashboardLoading, setDashboardLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [showCaseComposer, setShowCaseComposer] = useState(false);
  const [showVendorComposer, setShowVendorComposer] = useState(false);
  const [showPoComposer, setShowPoComposer] = useState(false);

  useEffect(() => {
    try {
      const saved = sessionStorage.getItem(SESSION_KEY);
      if (saved) {
        const parsed = JSON.parse(saved) as LocalSession;
        // Hydrate the client-only local session after the server-rendered shell mounts.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        if (parsed.tenantId && parsed.userId) setSession(parsed);
      }
    } catch {
      sessionStorage.removeItem(SESSION_KEY);
    }
    setSessionReady(true);
  }, []);

  const refreshWorkspace = useCallback(
    async (showLoading = false) => {
      if (!session) return;
      if (showLoading) setDashboardLoading(true);
      try {
        const [nextVendors, nextCases, nextOrders] = await Promise.all([
          apiRequest<Vendor[]>(session, "/vendors"),
          apiRequest<InvoiceCase[]>(session, "/cases"),
          apiRequest<PurchaseOrder[]>(session, "/purchase-orders"),
        ]);
        const caseDocuments = await Promise.all(
          nextCases.map((invoiceCase) =>
            apiRequest<DocumentRecord[]>(session, `/cases/${invoiceCase.id}/documents`).catch(
              () => [],
            ),
          ),
        );
        const nextDocuments = caseDocuments.flat();
        const nextReviews = await Promise.all(
          nextDocuments.map((document) =>
            apiRequest<ReviewStatus>(session, `/documents/${document.id}/review`)
              .then((result) => [document.id, result.state] as const)
              .catch(() => [document.id, "awaiting_analysis"] as const),
          ),
        );
        setVendors(nextVendors);
        setCases(nextCases);
        setPurchaseOrders(nextOrders);
        setDocuments(nextDocuments);
        setReviews(Object.fromEntries(nextReviews));
        setWorkspaceError("");
        setSelectedCaseId((current) => current || nextCases[0]?.id || "");
      } catch (error) {
        setWorkspaceError(errorMessage(error));
      } finally {
        if (showLoading) setDashboardLoading(false);
      }
    },
    [session],
  );

  useEffect(() => {
    if (!session) return;
    // This effect synchronizes the remote workspace and owns its polling lifecycle.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refreshWorkspace(true);
    const timer = window.setInterval(() => void refreshWorkspace(), 5_000);
    return () => window.clearInterval(timer);
  }, [session, refreshWorkspace]);

  useEffect(() => {
    if (!session || !selectedDocumentId) return;
    let active = true;
    // Show an explicit loading state while tenant-scoped evidence requests resolve.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setDetailLoading(true);
    const load = async () => {
      const [extractions, validations, reconciliations, analyses, review, audit, location] =
        await Promise.all([
          apiRequest<Extraction[]>(session, `/documents/${selectedDocumentId}/extractions`).catch(
            () => [],
          ),
          apiRequest<ValidationRun[]>(session, `/documents/${selectedDocumentId}/validations`).catch(
            () => [],
          ),
          apiRequest<ReconciliationRun[]>(
            session,
            `/documents/${selectedDocumentId}/reconciliations`,
          ).catch(() => []),
          apiRequest<AnalysisRun[]>(session, `/documents/${selectedDocumentId}/analysis`).catch(
            () => [],
          ),
          apiRequest<ReviewStatus>(session, `/documents/${selectedDocumentId}/review`).catch(
            () => null,
          ),
          apiRequest<AuditEvent[]>(session, `/documents/${selectedDocumentId}/audit-events`).catch(
            () => [],
          ),
          apiRequest<{ download_url: string }>(session, `/documents/${selectedDocumentId}`).catch(
            () => null,
          ),
        ]);
      if (!active) return;
      const extraction = extractions[0] ?? null;
      const values = extraction?.effective_data ?? {};
      setDetail({
        extraction,
        validation: validations[0] ?? null,
        reconciliation: reconciliations[0] ?? null,
        analyses,
        review,
        audit,
        downloadUrl: location?.download_url ?? null,
      });
      setFieldEdits(
        Object.fromEntries(
          EXTRACTION_FIELDS.map(([key]) => [key, values[key] ?? ""]),
        ),
      );
      setInvoiceLines((previous) => {
        if (previous.length) return previous;
        const subtotal = values.subtotal ?? "";
        return [
          {
            line_number: 1,
            item_code: "",
            description: values.vendor_name || "Invoice line item",
            quantity: "1",
            unit_price: subtotal,
            amount: subtotal,
          },
        ];
      });
      setDetailLoading(false);
    };
    void load().catch((error: unknown) => {
      if (!active) return;
      setGlobalError(errorMessage(error));
      setDetailLoading(false);
    });
    return () => {
      active = false;
    };
  }, [session, selectedDocumentId, refreshKey]);

  const selectedDocument = documents.find((document) => document.id === selectedDocumentId);
  const selectedCase = cases.find((invoiceCase) => invoiceCase.id === selectedCaseId);
  const selectedVendor = vendors.find((vendor) => vendor.id === selectedCase?.vendor_id);
  const selectedPo =
    purchaseOrders.find((order) => order.id === selectedPoId) ??
    purchaseOrders.find((order) => order.number === detail.extraction?.effective_data?.purchase_order_number);
  const reviewState = detail.review?.state ?? "awaiting_analysis";
  const latestAnalysis = detail.analyses[0] ?? null;
  const extractionValues = detail.extraction?.effective_data ?? {};
  const documentRows = useMemo(
    () =>
      documents
        .filter((document) => !selectedCaseId || document.case_id === selectedCaseId)
        .sort((left, right) => right.created_at.localeCompare(left.created_at)),
    [documents, selectedCaseId],
  );

  const signIn = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setGlobalError("");
    if (!/^[0-9a-f-]{36}$/i.test(tenantId) || !/^[0-9a-f-]{36}$/i.test(userId)) {
      setGlobalError("Enter the provisioned local tenant and user UUIDs.");
      return;
    }
    const nextSession = { tenantId: tenantId.trim(), userId: userId.trim() };
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(nextSession));
    setSession(nextSession);
  };

  const signOut = () => {
    sessionStorage.removeItem(SESSION_KEY);
    setSession(null);
    setSelectedDocumentId("");
    setSelectedCaseId("");
    setGlobalError("");
    setWorkspaceError("");
  };

  const runAction = async (label: string, action: () => Promise<void>) => {
    setBusy(label);
    setGlobalError("");
    setNotice("");
    try {
      await action();
      setRefreshKey((value) => value + 1);
      await refreshWorkspace();
    } catch (error) {
      setGlobalError(errorMessage(error));
    } finally {
      setBusy("");
    }
  };

  const addVendor = async () => {
    if (!session) return;
    const vendor = await apiRequest<Vendor>(session, "/vendors", {
      method: "POST",
      body: JSON.stringify({ name: vendorName, gstin: vendorGstin || null }),
    });
    setVendorName("");
    setVendorGstin("");
    setShowVendorComposer(false);
    await refreshWorkspace();
    setCaseVendorId(vendor.id);
    setNotice("Supplier added to this tenant.");
  };

  const createCase = async () => {
    if (!session) return;
    const invoiceCase = await apiRequest<InvoiceCase>(session, "/cases", {
      method: "POST",
      body: JSON.stringify({ vendor_id: caseVendorId || null }),
    });
    setSelectedCaseId(invoiceCase.id);
    setSelectedDocumentId("");
    setShowCaseComposer(false);
    setNotice("Invoice case created. Upload its invoice to begin processing.");
  };

  const uploadInvoice = async () => {
    if (!session || !selectedCaseId || !uploadFile) return;
    if (uploadFile.size > 20 * 1024 * 1024) throw new Error("Files must be 20 MiB or smaller.");
    const extension = uploadFile.name.split(".").pop()?.toLowerCase();
    const mediaType =
      uploadFile.type ||
      ({ pdf: "application/pdf", jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png" }[
        extension ?? ""
      ] ?? "");
    if (!mediaType) throw new Error("Choose a PDF, JPG or PNG invoice.");
    const target = await apiRequest<UploadTarget>(session, `/cases/${selectedCaseId}/documents`, {
      method: "POST",
      body: JSON.stringify({
        filename: uploadFile.name,
        media_type: mediaType,
        byte_size: uploadFile.size,
      }),
    });
    const uploaded = await fetch(target.upload_url, {
      method: "PUT",
      headers: target.required_headers,
      body: uploadFile,
    });
    if (!uploaded.ok) throw new Error("The private document upload did not complete.");
    await apiRequest(session, `/documents/${target.document_id}/complete`, { method: "POST" });
    setUploadFile(null);
    setSelectedDocumentId(target.document_id);
    setNotice("Invoice uploaded. OCR and redaction are running in the background.");
    await refreshWorkspace();
  };

  const saveCorrections = async () => {
    if (!session || !selectedDocumentId || !detail.extraction) return;
    const original = detail.extraction.effective_data ?? {};
    const changed = EXTRACTION_FIELDS.filter(([key]) => (fieldEdits[key] ?? "") !== (original[key] ?? ""));
    if (!changed.length) {
      setNotice("All extracted fields already match the saved values.");
      return;
    }
    for (const [field] of changed) {
      await apiRequest(session, `/documents/${selectedDocumentId}/extractions/${detail.extraction.id}/corrections/${field}`, {
        method: "POST",
        body: JSON.stringify({ value: fieldEdits[field] || null }),
      });
    }
    setNotice(`${changed.length} correction${changed.length === 1 ? "" : "s"} saved. Rerun checks before analysis.`);
  };

  const createPurchaseOrder = async () => {
    if (!session || !selectedCase?.vendor_id) {
      throw new Error("This case needs a supplier before you can create a purchase order.");
    }
    const description = poDescription.trim();
    const quantity = Number(poQuantity);
    const unitPrice = Number(poUnitPrice);
    if (!poNumber.trim() || !description || quantity <= 0 || unitPrice < 0) {
      throw new Error("Enter a PO number, line description, quantity and unit price.");
    }
    const amount = (quantity * unitPrice).toFixed(2);
    const order = await apiRequest<PurchaseOrder>(session, "/purchase-orders", {
      method: "POST",
      body: JSON.stringify({
        number: poNumber.trim(),
        vendor_id: selectedCase.vendor_id,
        lines: [
          {
            line_number: 1,
            item_code: null,
            description,
            quantity: poQuantity,
            unit_price: poUnitPrice,
            amount,
          },
        ],
      }),
    });
    setSelectedPoId(order.id);
    setShowPoComposer(false);
    setInvoiceLines([
      {
        line_number: 1,
        item_code: "",
        description,
        quantity: poQuantity,
        unit_price: poUnitPrice,
        amount,
      },
    ]);
    setNotice(`Purchase order ${order.number} added.`);
  };

  const recordFullReceipt = async () => {
    if (!session || !selectedPo || !selectedPo.lines.length) return;
    const datePart = new Date().toISOString().slice(0, 10).replaceAll("-", "");
    await apiRequest(session, `/purchase-orders/${selectedPo.id}/goods-receipts`, {
      method: "POST",
      body: JSON.stringify({
        number: `GRN-${datePart}`,
        lines: selectedPo.lines.map((line) => ({
          purchase_order_line_id: line.id,
          received_quantity: line.ordered_quantity,
        })),
      }),
    });
    setNotice("Receipt evidence recorded against the selected purchase order.");
  };

  const seedInvoiceLinesFromPo = () => {
    if (!selectedPo) return;
    setInvoiceLines(
      selectedPo.lines.map((line) => ({
        line_number: line.line_number,
        item_code: line.item_code ?? "",
        description: line.description,
        quantity: line.ordered_quantity,
        unit_price: line.unit_price,
        amount: line.amount,
      })),
    );
  };

  const reconcile = async () => {
    if (!session || !selectedDocumentId) return;
    if (!invoiceLines.length || invoiceLines.some((line) => !line.description || Number(line.quantity) <= 0)) {
      throw new Error("Enter a description and positive quantity for every invoice line.");
    }
    await apiRequest(session, `/documents/${selectedDocumentId}/reconcile`, {
      method: "POST",
      body: JSON.stringify({
        invoice_lines: invoiceLines.map((line) => ({
          ...line,
          item_code: line.item_code || null,
        })),
      }),
    });
    setNotice("Reconciliation saved with its PO and receipt evidence snapshot.");
  };

  const startAnalysis = async () => {
    if (!session || !selectedDocumentId) return;
    await apiRequest(session, `/documents/${selectedDocumentId}/analysis`, {
      method: "POST",
      body: JSON.stringify({ user_notes: analysisNotes || null }),
    });
    setNotice("Analysis report generated for human review.");
  };

  const submitDecision = async (decision: "approve" | "reject") => {
    if (!session || !selectedDocumentId || !detail.review?.analysis) return;
    if (decisionReason.trim().length < 3) throw new Error("Add a short reason for this decision.");
    await apiRequest(
      session,
      `/documents/${selectedDocumentId}/analysis/${detail.review.analysis.id}/decision`,
      {
        method: "POST",
        body: JSON.stringify({ decision, reason: decisionReason.trim() }),
      },
    );
    setDecisionReason("");
    setNotice(`Invoice ${decision === "approve" ? "approved" : "rejected"}. The decision is recorded in the audit history.`);
  };

  const addInvoiceLine = () => {
    setInvoiceLines((lines) => [
      ...lines,
      {
        line_number: lines.length + 1,
        item_code: "",
        description: "",
        quantity: "1",
        unit_price: "0.00",
        amount: "0.00",
      },
    ]);
  };

  const updateInvoiceLine = (index: number, field: keyof InvoiceLineDraft, value: string) => {
    setInvoiceLines((lines) => lines.map((line, lineIndex) => (lineIndex === index ? { ...line, [field]: value } : line)));
  };

  if (!sessionReady) {
    return <div className="splash"><div className="brand-mark">F</div><span>FinGuard</span></div>;
  }

  if (!session) {
    return (
      <main className="login-page">
        <div className="login-visual">
          <div className="login-brand"><span className="brand-mark">F</span><span>FinGuard</span></div>
          <div className="login-copy">
            <span className="eyebrow light">ACCOUNTS PAYABLE CONTROL</span>
            <h1>Clear decisions.<br />Confident payments.</h1>
            <p>One review workspace for invoice evidence, deterministic checks and accountable human decisions.</p>
            <div className="login-proof"><span className="proof-check"><Icon name="check" size={14} /></span><span>Every decision linked to its evidence</span></div>
          </div>
          <span className="login-footnote">Built for India · GST · INR</span>
        </div>
        <div className="login-panel">
          <div className="login-form-wrap">
            <Badge tone="blue">LOCAL DEVELOPMENT</Badge>
            <h2>Sign in to your workspace</h2>
            <p className="muted">Use an existing local user and tenant UUID provisioned in your database.</p>
            {globalError && <div className="alert alert-error" role="alert">{globalError}</div>}
            <form className="form-stack" onSubmit={signIn}>
              <label className="field"><span>Tenant ID</span><input required autoComplete="off" placeholder="00000000-0000-4000-8000-000000000001" value={tenantId} onChange={(event) => setTenantId(event.target.value)} /></label>
              <label className="field"><span>User ID</span><input required autoComplete="off" placeholder="00000000-0000-4000-8000-000000000002" value={userId} onChange={(event) => setUserId(event.target.value)} /></label>
              <button className="button button-primary button-full" type="submit">Open workspace <Icon name="arrow" size={16} /></button>
            </form>
            <div className="auth-note"><Icon name="shield" size={16} /><span>This local sign-in uses the backend’s development bearer credential. Production Cognito login is not configured in this local MVP.</span></div>
          </div>
          <span className="login-copyright">FinGuard · Private by design</span>
        </div>
      </main>
    );
  }

  const statusTone = (value: string): string => {
    if (["approved", "passed", "matched", "stored"].includes(value)) return "green";
    if (["pending", "queued", "review", "incomplete", "reanalysis_required"].includes(value)) return "amber";
    if (["failed", "rejected", "discrepancy", "error"].includes(value)) return "red";
    return "neutral";
  };

  const runLatestValidation = () =>
    runAction("validation", async () => {
      if (!session || !selectedDocumentId) return;
      await apiRequest(session, `/documents/${selectedDocumentId}/validate`, { method: "POST" });
      setNotice("Deterministic validation completed.");
    });

  const runReconciliation = () => runAction("reconciliation", reconcile);
  const saveAnalysis = () => runAction("analysis", startAnalysis);

  const currentCounts = {
    cases: cases.length,
    documents: documents.length,
    processing: documents.filter((document) => ["pending_upload", "uploaded", "queued"].includes(document.status)).length,
    reviews: Object.values(reviews).filter((state) => state === "pending").length,
  };

  const selectedPODocument = selectedPo ?? purchaseOrders.find((order) => order.number === extractionValues.purchase_order_number);

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand"><span className="brand-mark">F</span><span>FinGuard</span></div>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Main navigation">
          <a href="#overview" className="nav-item active"><Icon name="grid" />Overview<span className="nav-dot" /></a>
          <a href="#invoices" className="nav-item"><Icon name="file" />Invoices<span className="nav-count">{documents.length}</span></a>
          <a href="#reviews" className="nav-item"><Icon name="shield" />Human review{currentCounts.reviews > 0 && <span className="nav-count attention">{currentCounts.reviews}</span>}</a>
          <a href="#activity" className="nav-item"><Icon name="clock" />Audit history</a>
        </nav>
        <div className="sidebar-bottom">
          <div className="stack-indicator"><span className="online-dot" /><span>Local services connected</span></div>
          <button className="account-button" onClick={signOut} type="button">
            <span className="avatar">{session.userId.slice(0, 1).toUpperCase()}</span>
            <span className="account-copy"><strong>Local user</strong><small>{shortId(session.userId)}</small></span>
            <Icon name="settings" size={16} />
          </button>
        </div>
      </aside>

      <section className="main-column" id="overview">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-sep">/</span><strong>Overview</strong></div>
          <div className="topbar-right"><span className="tenant-chip"><span className="tenant-dot" />Tenant <b>{shortId(session.tenantId)}</b></span><button className="button button-primary button-sm" onClick={() => setShowCaseComposer(true)} type="button"><Icon name="plus" size={15} />New invoice</button></div>
        </header>

        <div className="page-content">
          {globalError && <div className="alert alert-error" role="alert"><span>{globalError}</span><button aria-label="Dismiss error" onClick={() => setGlobalError("")}>×</button></div>}
          {notice && <div className="alert alert-success" role="status"><span>{notice}</span><button aria-label="Dismiss notice" onClick={() => setNotice("")}>×</button></div>}

          <div className="page-heading">
            <div><span className="eyebrow">AP OPERATIONS · INDIA</span><h1>Invoice workspace</h1><p>Review evidence, run checks and keep every decision traceable.</p></div>
            <button className="button button-secondary" type="button" onClick={() => void refreshWorkspace(true)} disabled={dashboardLoading}><Icon name="clock" size={16} />{dashboardLoading ? "Refreshing…" : "Refresh data"}</button>
          </div>

          {workspaceError && <div className="alert alert-error" role="alert">{workspaceError}</div>}

          <div className="metrics-grid">
            <Metric label="Invoice cases" value={currentCounts.cases} note="Tenant workspace" icon="grid" tone="violet" />
            <Metric label="Documents" value={currentCounts.documents} note="All supported files" icon="file" tone="blue" />
            <Metric label="Processing" value={currentCounts.processing} note="Waiting for OCR" icon="clock" tone="amber" />
            <Metric label="Awaiting review" value={currentCounts.reviews} note="Human decision required" icon="shield" tone="green" />
          </div>

          {showCaseComposer && (
            <section className="composer-card" aria-labelledby="new-case-title">
              <div className="composer-heading"><div><span className="eyebrow">START A WORKFLOW</span><h2 id="new-case-title">Create invoice case</h2></div><button className="icon-button" aria-label="Close" onClick={() => setShowCaseComposer(false)}>×</button></div>
              <div className="composer-grid">
                <label className="field"><span>Supplier</span><select value={caseVendorId} onChange={(event) => setCaseVendorId(event.target.value)}><option value="">Select a supplier</option>{vendors.map((vendor) => <option key={vendor.id} value={vendor.id}>{vendor.name}{vendor.gstin ? ` · ${vendor.gstin}` : ""}</option>)}</select></label>
                <div className="inline-action"><button className="text-button" type="button" onClick={() => setShowVendorComposer((value) => !value)}><Icon name="plus" size={15} />Add supplier</button><button className="button button-primary" type="button" disabled={!caseVendorId || !!busy} onClick={() => void runAction("case", createCase)}>Create case</button></div>
              </div>
              {showVendorComposer && <div className="nested-form"><label className="field"><span>Supplier name</span><input value={vendorName} onChange={(event) => setVendorName(event.target.value)} placeholder="Example Industrial Supplies" /></label><label className="field"><span>GSTIN <small>Optional</small></span><input maxLength={15} value={vendorGstin} onChange={(event) => setVendorGstin(event.target.value.toUpperCase())} placeholder="27ABCDE1234F1Z5" /></label><button className="button button-secondary" type="button" disabled={!vendorName.trim() || !!busy} onClick={() => void runAction("vendor", addVendor)}>Save supplier</button></div>}
              {!vendors.length && <p className="inline-note">Add a supplier before creating an invoice case.</p>}
            </section>
          )}

          <div className="content-grid">
            <section className="panel invoice-panel" id="invoices">
              <div className="panel-heading"><div><h2>Recent invoices</h2><p>Choose an invoice to open its review workspace.</p></div><button className="button button-quiet button-sm" onClick={() => setShowCaseComposer(true)} type="button"><Icon name="plus" size={15} />Add case</button></div>
              {dashboardLoading && !documents.length ? <div className="empty-state"><span className="loading-ring" />Loading tenant records…</div> : documents.length === 0 ? <div className="empty-state"><span className="empty-icon"><Icon name="file" size={22} /></span><strong>No invoices yet</strong><span>Create a case and upload a PDF, JPG or PNG to begin.</span><button className="button button-primary button-sm" type="button" onClick={() => setShowCaseComposer(true)}><Icon name="plus" size={15} />Create first case</button></div> : <div className="table-wrap"><table><thead><tr><th>Invoice / supplier</th><th>Case status</th><th>Review</th><th>Uploaded</th><th></th></tr></thead><tbody>{documentRows.map((document) => {
                const invoiceCase = cases.find((item) => item.id === document.case_id);
                const vendor = vendors.find((item) => item.id === invoiceCase?.vendor_id);
                const review = reviews[document.id] ?? "awaiting_analysis";
                return <tr key={document.id} className={selectedDocumentId === document.id ? "selected-row" : ""} onClick={() => { setSelectedCaseId(document.case_id); setSelectedDocumentId(document.id); setSelectedPoId(""); setInvoiceLines([]); }} tabIndex={0} onKeyDown={(event) => { if (event.key === "Enter") { setSelectedCaseId(document.case_id); setSelectedDocumentId(document.id); } }}>
                  <td><div className="invoice-cell"><span className="file-icon"><Icon name="file" size={17} /></span><span><strong>{fieldFromFilename(document.filename, "Invoice")}</strong><small>{vendor?.name ?? "Supplier not linked"}</small></span></div></td>
                  <td><Badge tone={statusTone(document.failure_code ? "failed" : document.status)}>{document.failure_code ? "Failed" : labelStatus(document.status)}</Badge></td>
                  <td><Badge tone={statusTone(review)}>{labelStatus(review)}</Badge></td>
                  <td className="date-cell">{dateLabel(document.created_at)}</td>
                  <td><button className="row-action" type="button" aria-label={`Open ${document.filename}`}><Icon name="arrow" size={16} /></button></td>
                </tr>;
              })}</tbody></table></div>}
            </section>

            <aside className="panel side-panel">
              <div className="panel-heading compact"><div><h2>Control center</h2><p>Built into every invoice review</p></div><span className="control-icon"><Icon name="shield" size={19} /></span></div>
              <div className="control-list">
                <div className="control-row"><span className="control-mark green-mark"><Icon name="check" size={14} /></span><div><strong>Deterministic checks</strong><small>GST, arithmetic and supplier rules</small></div></div>
                <div className="control-row"><span className="control-mark blue-mark"><Icon name="file" size={14} /></span><div><strong>Evidence-linked analysis</strong><small>Policy references stay traceable</small></div></div>
                <div className="control-row"><span className="control-mark amber-mark"><Icon name="shield" size={14} /></span><div><strong>Human decision required</strong><small>AI never approves or pays</small></div></div>
              </div>
              <div className="control-foot"><span className="online-dot" />Backend authorization remains authoritative</div>
              <div className="upload-card">
                <div className="upload-heading"><div><strong>Upload invoice</strong><small>PDF, JPG or PNG · up to 20 MiB</small></div></div>
                <label className="field upload-case"><span>Invoice case</span><select value={selectedCaseId} onChange={(event) => setSelectedCaseId(event.target.value)}><option value="">Select case</option>{cases.map((invoiceCase) => <option key={invoiceCase.id} value={invoiceCase.id}>{shortId(invoiceCase.id)} · {vendors.find((vendor) => vendor.id === invoiceCase.vendor_id)?.name ?? "Unlinked supplier"}</option>)}</select></label>
                <label className="upload-input"><Icon name="upload" size={15} /><span>{uploadFile?.name ?? "Choose a document"}</span><input type="file" accept="application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png" onChange={(event) => setUploadFile(event.target.files?.[0] ?? null)} /></label>
                <div className="upload-actions"><button className="button button-primary button-sm" type="button" disabled={!uploadFile || !selectedCaseId || !!busy} onClick={() => void runAction("upload", uploadInvoice)}><Icon name="upload" size={14} />{busy === "upload" ? "Uploading…" : "Upload securely"}</button></div>
                <a className="synthetic-link" href="/demo-invoice.pdf" download><Icon name="file" size={13} />Download synthetic demo invoice</a>
              </div>
            </aside>
          </div>

          {selectedDocument && <section className="review-workspace" id="reviews">
            <div className="review-header">
              <div className="review-title"><button className="back-link" type="button" onClick={() => setSelectedDocumentId("")}>← All invoices</button><div className="review-document-title"><span className="file-icon large"><Icon name="file" size={18} /></span><div><span className="eyebrow">INVOICE REVIEW</span><h2>{fieldEdits.document_number || selectedDocument.filename}</h2><p>{selectedVendor?.name ?? "Supplier not linked"} <span>·</span> {money(fieldEdits.total_amount)}</p></div></div></div>
              <div className="review-header-actions"><Badge tone={statusTone(reviewState)}>{labelStatus(reviewState)}</Badge>{detail.downloadUrl && <a className="button button-secondary button-sm" href={detail.downloadUrl} target="_blank" rel="noreferrer">View source file <Icon name="arrow" size={14} /></a>}</div>
            </div>

            <div className="step-strip">
              <Stage label="Upload" done={selectedDocument.status === "stored" || selectedDocument.status === "queued"} active={["uploaded", "queued"].includes(selectedDocument.status)} number="01" />
              <Stage label="Extract" done={detail.extraction?.status === "succeeded"} active={selectedDocument.status === "queued"} number="02" />
              <Stage label="Validate" done={!!detail.validation} active={!!detail.extraction && !detail.validation} number="03" />
              <Stage label="Reconcile" done={!!detail.reconciliation} active={!!detail.validation && !detail.reconciliation} number="04" />
              <Stage label="Human review" done={reviewState === "approved" || reviewState === "rejected"} active={reviewState === "pending"} number="05" />
            </div>

            {detailLoading ? <div className="empty-state detail-loading"><span className="loading-ring" />Loading invoice evidence…</div> : selectedDocument.failure_code ? <div className="alert alert-error">Processing failed: {selectedDocument.failure_code}. Check the worker and retry after resolving the issue.</div> : selectedDocument.status !== "stored" ? <div className="processing-card"><span className="loading-ring" /><div><strong>Secure processing in progress</strong><p>The worker is checking the uploaded file, extracting fields and redacting OCR text. This panel refreshes automatically.</p><Badge tone={statusTone(selectedDocument.status)}>{labelStatus(selectedDocument.status)}</Badge></div></div> : !detail.extraction ? <div className="alert alert-warning">The document is stored, but no extraction run is available yet. Refresh in a moment or check worker logs.</div> : <div className="review-grid">
              <div className="review-main">
                <section className="panel evidence-panel">
                  <div className="section-heading"><div><span className="section-kicker">01 · SOURCE REVIEW</span><h3>Extracted invoice fields</h3><p>Check the values against the original document. Corrections are recorded as history.</p></div><Badge tone={statusTone(detail.extraction.status)}>{labelStatus(detail.extraction.status)}</Badge></div>
                  <div className="field-grid">{EXTRACTION_FIELDS.map(([key, label]) => <label className="field" key={key}><span>{label}{detail.extraction?.field_confidence?.[key] != null && <small>{detail.extraction.field_confidence[key]?.toFixed(0)}% confidence</small>}</span><input value={fieldEdits[key] ?? ""} onChange={(event) => setFieldEdits((values) => ({ ...values, [key]: event.target.value }))} /></label>)}</div>
                  <div className="section-actions"><span className="inline-note">Original OCR and uploaded file stay unchanged.</span><button className="button button-secondary" type="button" disabled={!!busy} onClick={() => void runAction("corrections", saveCorrections)}>{busy === "corrections" ? "Saving…" : "Save corrections"}</button></div>
                </section>

                <section className="panel evidence-panel">
                  <div className="section-heading"><div><span className="section-kicker">02 · DETERMINISTIC CHECKS</span><h3>Validation and reconciliation</h3><p>Python rules own the result. Findings include their evidence snapshots.</p></div>{detail.validation && <Badge tone={statusTone(detail.validation.status)}>{labelStatus(detail.validation.status)}</Badge>}</div>
                  <div className="action-bar"><div><strong>Invoice validation</strong><small>GSTIN structure, vendor, duplicate and arithmetic checks</small></div><button className="button button-secondary button-sm" type="button" disabled={!!busy} onClick={() => void runLatestValidation()}>{busy === "validation" ? "Running…" : detail.validation ? "Rerun validation" : "Run validation"}</button></div>
                  {detail.validation && <FindingList findings={detail.validation.findings} empty="No validation discrepancies were found." />}
                  <div className="procurement-block">
                    <div className="action-bar"><div><strong>Purchase order & receipt evidence</strong><small>{selectedPODocument ? `${selectedPODocument.number} · ${selectedPODocument.lines.length} PO line${selectedPODocument.lines.length === 1 ? "" : "s"}` : "Add or select a tenant PO to reconcile this invoice."}</small></div><div className="button-row"><button className="button button-quiet button-sm" type="button" onClick={() => { const number = fieldEdits.purchase_order_number ?? ""; setPoNumber(number); setPoUnitPrice(fieldEdits.subtotal ?? ""); setShowPoComposer((value) => !value); }}>{selectedPODocument ? "Add PO" : "Create PO"}</button>{selectedPODocument && <button className="button button-quiet button-sm" type="button" disabled={!!busy} onClick={() => void runAction("receipt", recordFullReceipt)}>Record full receipt</button>}</div></div>
                    {showPoComposer && <div className="nested-form procurement-form"><label className="field"><span>PO number</span><input value={poNumber} onChange={(event) => setPoNumber(event.target.value)} /></label><label className="field"><span>Line description</span><input value={poDescription} onChange={(event) => setPoDescription(event.target.value)} /></label><label className="field"><span>Quantity</span><input inputMode="decimal" value={poQuantity} onChange={(event) => setPoQuantity(event.target.value)} /></label><label className="field"><span>Unit price (INR)</span><input inputMode="decimal" value={poUnitPrice} onChange={(event) => setPoUnitPrice(event.target.value)} /></label><button className="button button-primary" type="button" disabled={!!busy} onClick={() => void runAction("purchase-order", createPurchaseOrder)}>Save purchase order</button></div>}
                    {purchaseOrders.filter((order) => order.vendor_id === selectedCase?.vendor_id).length > 0 && <label className="field po-select"><span>Match purchase order</span><select value={selectedPo?.id ?? ""} onChange={(event) => { setSelectedPoId(event.target.value); const order = purchaseOrders.find((item) => item.id === event.target.value); if (order) setInvoiceLines(order.lines.map((line) => ({ line_number: line.line_number, item_code: line.item_code ?? "", description: line.description, quantity: line.ordered_quantity, unit_price: line.unit_price, amount: line.amount }))); }}><option value="">Select PO</option>{purchaseOrders.filter((order) => order.vendor_id === selectedCase?.vendor_id).map((order) => <option key={order.id} value={order.id}>{order.number}</option>)}</select></label>}
                    {selectedPODocument && <div className="po-summary"><span><b>{selectedPODocument.number}</b> · supplier {shortId(selectedPODocument.vendor_id)}</span>{selectedPODocument.lines.map((line) => <span key={line.id}>{line.description} · {line.ordered_quantity} × {money(line.unit_price)} = {money(line.amount)}</span>)}</div>}
                  </div>

                  <div className="line-editor-heading"><div><strong>Invoice line items</strong><small>Enter the invoice lines used for deterministic PO matching.</small></div>{selectedPODocument && <button className="text-button" type="button" onClick={seedInvoiceLinesFromPo}>Copy selected PO lines</button>}</div>
                  <div className="line-editor">{invoiceLines.map((line, index) => <div className="line-row" key={`${line.line_number}-${index}`}><span className="line-number">{String(index + 1).padStart(2, "0")}</span><input aria-label="Line description" placeholder="Description" value={line.description} onChange={(event) => updateInvoiceLine(index, "description", event.target.value)} /><input aria-label="Quantity" inputMode="decimal" placeholder="Qty" value={line.quantity} onChange={(event) => updateInvoiceLine(index, "quantity", event.target.value)} /><input aria-label="Unit price" inputMode="decimal" placeholder="Unit price" value={line.unit_price} onChange={(event) => updateInvoiceLine(index, "unit_price", event.target.value)} /><input aria-label="Line amount" inputMode="decimal" placeholder="Amount" value={line.amount} onChange={(event) => updateInvoiceLine(index, "amount", event.target.value)} /></div>)}<button className="text-button add-line" type="button" onClick={addInvoiceLine}><Icon name="plus" size={15} />Add invoice line</button></div>
                  <div className="section-actions"><span className="inline-note">A missing GRN is incomplete evidence, not proof of non-delivery.</span><button className="button button-secondary" type="button" disabled={!!busy || !detail.validation} onClick={() => void runReconciliation()}>{busy === "reconciliation" ? "Reconciling…" : detail.reconciliation ? "Rerun reconciliation" : "Run reconciliation"}</button></div>
                  {detail.reconciliation && <div className="reconciliation-result"><div className="result-header"><strong>Latest reconciliation</strong><Badge tone={statusTone(detail.reconciliation.status)}>{labelStatus(detail.reconciliation.status)}</Badge></div><FindingList findings={detail.reconciliation.findings} empty="No reconciliation findings were returned." /><EvidenceSnapshot snapshot={detail.reconciliation.evidence_snapshot} /></div>}
                </section>

                <section className="panel evidence-panel">
                  <div className="section-heading"><div><span className="section-kicker">03 · AI EXPLANATION</span><h3>Evidence-linked analysis</h3><p>Analysis explains deterministic outcomes and never makes the approval decision.</p></div>{latestAnalysis && <Badge tone={statusTone(latestAnalysis.status)}>{labelStatus(latestAnalysis.status)}</Badge>}</div>
                  <label className="field notes-field"><span>Reviewer context <small>Optional · redacted before LLM use</small></span><textarea rows={3} maxLength={4000} placeholder="Add context that may help a reviewer understand this invoice." value={analysisNotes} onChange={(event) => setAnalysisNotes(event.target.value)} /></label>
                  <div className="section-actions"><span className="inline-note">Requires fresh validation and reconciliation results.</span><button className="button button-primary" type="button" disabled={!!busy || !detail.validation || !detail.reconciliation} onClick={() => void saveAnalysis()}>{busy === "analysis" ? "Generating…" : latestAnalysis ? "Generate new analysis" : "Generate analysis"}<Icon name="arrow" size={15} /></button></div>
                  {latestAnalysis?.status === "failed" && <div className="alert alert-error">Analysis failed: {latestAnalysis.failure_code}. Resolve the issue and generate a new run.</div>}
                  {latestAnalysis?.report && <div className="report-card"><div className="report-summary"><span className="report-spark">✦</span><div><strong>Reviewer summary</strong><p>{latestAnalysis.report.summary}</p><div className="reference-list">{latestAnalysis.report.summary_evidence_references?.map((reference) => <Badge key={reference} tone="blue">{reference.startsWith("policy:") ? "Policy reference" : "Finding evidence"}</Badge>)}</div></div></div>
                    <div className="explanation-list">{latestAnalysis.report.explanations?.map((item) => <article className="explanation" key={item.finding_id}><div><Badge tone="blue">{item.finding_id.split(":")[0]}</Badge><span className="explanation-id">{shortId(item.finding_id.split(":")[1] ?? item.finding_id)}</span></div><p>{item.explanation}</p><small>Evidence references: {item.evidence_references.length}</small></article>)}</div>
                    {latestAnalysis.report.policy_citations?.length ? <div className="policy-citations"><strong>Approved policy evidence</strong>{latestAnalysis.report.policy_citations.map((citation, index) => <article key={String(citation.id ?? index)}><span className="policy-icon"><Icon name="file" size={15} /></span><div><b>{String(citation.title ?? citation.policy_key ?? "Policy")}</b><small>{String(citation.source_reference ?? "Internal policy")} · v{String(citation.version ?? "—")}</small><p>{String(citation.text ?? "")}</p></div></article>)}</div> : <p className="inline-note">No approved policy excerpts were retrieved for this report.</p>}
                  </div>}
                </section>

                <section className="panel evidence-panel" id="activity">
                  <div className="section-heading"><div><span className="section-kicker">04 · HUMAN DECISION</span><h3>Approval gate</h3><p>Only a separate approver can make a final decision for this analysis.</p></div><Badge tone={statusTone(reviewState)}>{labelStatus(reviewState)}</Badge></div>
                  {reviewState === "approved" || reviewState === "rejected" ? <div className={`decision-result ${reviewState}`}><span className="decision-icon"><Icon name={reviewState === "approved" ? "check" : "file"} /></span><div><strong>Invoice {reviewState}</strong><p>{String(detail.review?.decision?.details.reason ?? "Decision recorded.")}</p><small>Recorded by {detail.review?.decision ? shortId(detail.review.decision.actor_id) : "—"} · {dateLabel(detail.review?.decision?.created_at)}</small></div></div> : reviewState === "reanalysis_required" ? <div className="alert alert-warning">Evidence changed after the last report. Rerun validation, reconciliation and analysis; the earlier decision remains in history but no longer applies to current evidence.</div> : reviewState === "pending" ? <div className="decision-form"><div className="approval-context"><Icon name="shield" size={17} /><span>Backend permissions are checked when you submit. The analysis requester and case creator cannot approve their own work.</span></div><label className="field"><span>Decision reason</span><textarea rows={2} minLength={3} maxLength={2000} required placeholder="Explain the evidence behind your decision." value={decisionReason} onChange={(event) => setDecisionReason(event.target.value)} /></label><div className="decision-buttons"><button className="button button-danger-outline" type="button" disabled={!!busy || decisionReason.trim().length < 3} onClick={() => void runAction("decision", () => submitDecision("reject"))}>Reject invoice</button><button className="button button-success" type="button" disabled={!!busy || decisionReason.trim().length < 3} onClick={() => void runAction("decision", () => submitDecision("approve"))}><Icon name="check" size={16} />Approve invoice</button></div><p className="no-payment-note"><Icon name="shield" size={14} />Approval records a decision only. FinGuard does not execute payments.</p></div> : <div className="empty-inline"><span className="empty-icon small"><Icon name="clock" size={18} /></span><div><strong>{reviewState === "analysis_failed" ? "Analysis needs attention" : "Ready for analysis"}</strong><p>{reviewState === "analysis_failed" ? "The latest run failed. Correct inputs or retry analysis before requesting approval." : "Complete validation, reconciliation and report generation to send this invoice for review."}</p></div></div>}
                </section>
              </div>

              <aside className="review-aside">
                <section className="panel meta-panel"><div className="panel-heading compact"><div><h3>Invoice record</h3><p>Tenant-scoped source data</p></div></div><dl className="meta-list"><div><dt>Supplier</dt><dd>{selectedVendor?.name ?? fieldEdits.vendor_name ?? "—"}</dd></div><div><dt>GSTIN</dt><dd className="mono">{fieldEdits.vendor_gstin || selectedVendor?.gstin || "—"}</dd></div><div><dt>Invoice date</dt><dd>{fieldEdits.document_date || "—"}</dd></div><div><dt>PO reference</dt><dd>{fieldEdits.purchase_order_number || "—"}</dd></div><div><dt>Currency</dt><dd>{fieldEdits.currency || "INR"}</dd></div><div className="meta-total"><dt>Total amount</dt><dd>{money(fieldEdits.total_amount)}</dd></div></dl></section>
                <section className="panel meta-panel"><div className="panel-heading compact"><div><h3>Run history</h3><p>Each source version stays traceable</p></div><span className="history-count">{detail.analyses.length}</span></div>{detail.analyses.length ? <div className="history-list">{detail.analyses.map((analysis) => <div className="history-row" key={analysis.id}><span className={`history-dot ${analysis.id === latestAnalysis?.id ? "current" : ""}`} /><div><strong>{analysis.id === latestAnalysis?.id ? "Current analysis" : "Previous analysis"}</strong><small>{analysis.provider} · {analysis.model}</small></div><Badge tone={statusTone(analysis.status)}>{labelStatus(analysis.status)}</Badge></div>)}</div> : <div className="small-empty">No analysis runs yet.</div>}</section>
                <section className="panel meta-panel audit-panel"><div className="panel-heading compact"><div><h3>Audit history</h3><p>Append-only event sequence</p></div><span className="history-count">{detail.audit.length}</span></div>{detail.audit.length ? <div className="audit-list">{detail.audit.slice().reverse().map((event) => <div className="audit-event" key={event.id}><span className="audit-marker" /><div><strong>{auditTitle(event.event_type, event.details)}</strong><small>Actor {shortId(event.actor_id)} · {dateLabel(event.created_at)}</small>{typeof event.details.reason === "string" && <p>“{event.details.reason}”</p>}</div></div>)}</div> : <div className="small-empty">Analysis, corrections and decisions appear here.</div>}</section>
              </aside>
            </div>}
          </section>}

          <footer className="page-footer"><span>FinGuard · AP control for India</span><span>Private documents · Human decision required · No payment execution</span></footer>
        </div>
      </section>
    </main>
  );
}

function Metric({ label, value, note, icon, tone }: { label: string; value: number; note: string; icon: string; tone: string }) {
  return <article className="metric-card"><span className={`metric-icon ${tone}`}><Icon name={icon} size={19} /></span><span className="metric-label">{label}</span><strong>{value}</strong><small>{note}</small></article>;
}

function Stage({ label, done, active, number }: { label: string; done: boolean; active: boolean; number: string }) {
  return <div className={`stage ${done ? "done" : ""} ${active ? "current" : ""}`}><span className="stage-number">{done ? <Icon name="check" size={13} /> : number}</span><span>{label}</span><i /></div>;
}

function FindingList({ findings, empty }: { findings: Finding[]; empty: string }) {
  if (!findings?.length) return <div className="finding-empty"><span className="finding-check"><Icon name="check" size={14} /></span>{empty}</div>;
  return <div className="finding-list">{findings.map((finding, index) => <article className="finding-row" key={`${finding.code}-${index}`}><span className={`finding-mark ${finding.severity}`} /> <div className="finding-copy"><div><strong>{finding.code.replaceAll("_", " ")}</strong><Badge tone={finding.severity === "error" ? "red" : finding.severity === "warning" ? "amber" : "blue"}>{finding.severity}</Badge></div><p>{finding.message}</p>{finding.field && <small>Field: {finding.field}</small>}<details><summary>View evidence</summary><pre>{JSON.stringify(finding.evidence, null, 2)}</pre></details></div></article>)}</div>;
}

function EvidenceSnapshot({ snapshot }: { snapshot: Record<string, unknown> }) {
  const lines = Object.entries(snapshot).filter(([, value]) => typeof value === "string" || typeof value === "number");
  return <details className="snapshot"><summary>Reconciliation evidence snapshot</summary><dl>{lines.map(([key, value]) => <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{String(value)}</dd></div>)}</dl></details>;
}

function labelStatus(status: string): string {
  const words: Record<string, string> = {
    pending_upload: "Awaiting upload",
    uploaded: "Uploaded",
    queued: "Processing",
    stored: "Stored",
    failed: "Failed",
    awaiting_analysis: "Awaiting analysis",
    analysis_failed: "Analysis failed",
    reanalysis_required: "Reanalysis required",
    pending: "Pending review",
    approved: "Approved",
    rejected: "Rejected",
    passed: "Passed",
    review: "Review",
    discrepancy: "Discrepancy",
    incomplete: "Incomplete evidence",
    matched: "Matched",
    not_applicable: "Not applicable",
    succeeded: "Complete",
  };
  return words[status] ?? status.replaceAll("_", " ");
}

function fieldFromFilename(filename: string, fallback: string): string {
  const stem = filename.replace(/\.[^.]+$/, "").replaceAll("_", " ").replaceAll("-", " ");
  return stem.trim() || fallback;
}

function auditTitle(type: string, details: Record<string, unknown>): string {
  if (type === "invoice_decision") return `Invoice ${details.decision ?? "decision"}`;
  if (type === "extraction_corrected") return `Corrected ${details.field_name ?? "an extracted field"}`;
  if (type === "analysis_generated") return `Analysis ${details.status ?? "generated"}`;
  return type.replaceAll("_", " ");
}
