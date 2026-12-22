"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import Link from "next/link";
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
  apiRequestGlobal,
} from "@/lib/finguard";
import { authenticate, confirmRegistration, currentAccessToken, register, signOutCognito } from "@/lib/cognito";

type InvoiceLineDraft = {
  line_number: number;
  item_code: string;
  description: string;
  quantity: string;
  unit_price: string;
  amount: string;
};

type ProcurementDraftLine = {
  description: string;
  quantity: string;
  unit_price: string;
  amount: string;
  received_quantity: string;
  purchase_order_line_id: string;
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
type WorkspacePage = "dashboard" | "cases" | "reviews" | "admin" | "activity";
type WorkspaceAuditEvent = {
  id: string;
  source: "document" | "membership";
  event_type: string;
  actor_id: string;
  created_at: string;
  details: Record<string, unknown>;
  document_id?: string | null;
  target_user_id?: string | null;
};
const EXTRACTION_FIELDS = [
  ["document_type", "Document type"],
  ["document_number", "Document number"],
  ["document_date", "Document date"],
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
  ["line_description", "Line description"],
  ["quantity", "Quantity"],
  ["unit_price", "Unit price"],
  ["received_quantity", "Received quantity"],
  ["line_items", "Line items"],
] as const;
const PROCUREMENT_FIELDS = {
  purchase_order: ["document_type", "document_number", "document_date", "vendor_name", "vendor_gstin"],
  goods_receipt: ["document_type", "document_number", "document_date", "purchase_order_number", "vendor_name"],
} as const;

function parseLineItems(value: string | null | undefined): ProcurementDraftLine[] {
  if (!value) return [];
  try {
    const parsed = JSON.parse(value) as Array<Record<string, unknown>>;
    return parsed.map((line) => ({
      description: String(line.description ?? ""),
      quantity: String(line.quantity ?? ""),
      unit_price: String(line.unit_price ?? ""),
      amount: String(line.amount ?? ""),
      received_quantity: String(line.received_quantity ?? line.quantity ?? ""),
      purchase_order_line_id: String(line.purchase_order_line_id ?? ""),
    }));
  } catch {
    return [];
  }
}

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
    logout: "M10 17l5-5-5-5 M15 12H3 M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6",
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

function extractionFailureMessage(code: string | null): string {
  const messages: Record<string, string> = {
    ocr_space_timeout: "OCR.space did not respond in time. Retry in a moment or try again later.",
    ocr_space_network_error: "FinGuard could not reach OCR.space. Check the connection and retry.",
    ocr_space_rate_limited: "OCR.space's free quota or rate limit was reached. Wait and retry, or check your OCR.space quota.",
    ocr_space_file_too_large: "OCR.space's free endpoint accepts files up to 1 MB. Use a smaller synthetic test file or select Textract.",
    ocr_space_page_limit_exceeded: "OCR.space's free endpoint accepts up to 3 PDF pages. Use a shorter synthetic test file or select Textract.",
    ocr_space_processing_failed: "OCR.space could not process this file. Check the file and retry later.",
    ocr_space_results_missing: "OCR.space returned no extracted text. Check the document and retry.",
  };
  return messages[code ?? ""] ?? "Document extraction failed. Retry extraction or check the worker logs.";
}

export default function Workbench() {
  const pathname = usePathname();
  const router = useRouter();
  const routeParts = pathname.split("/").filter(Boolean);
  const requestedPage = routeParts[0] as WorkspacePage | undefined;
  const page: WorkspacePage = ["cases", "reviews", "admin", "activity"].includes(requestedPage ?? "")
    ? requestedPage as WorkspacePage
    : "dashboard";
  const routeCaseId = page === "cases" ? routeParts[1] : undefined;
  const routeDocumentId = page === "cases" ? routeParts[2] : page === "reviews" ? routeParts[1] : undefined;
  const selectedDocumentId = routeDocumentId ?? "";
  const [session, setSession] = useState<LocalSession | null>(null);
  const [sessionReady, setSessionReady] = useState(false);
  const [userId, setUserId] = useState("");
  const [tenantId, setTenantId] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmationCode, setConfirmationCode] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [authMode, setAuthMode] = useState<"signin" | "signup" | "confirm" | "new-password" | "workspace" | "select-workspace">("signin");
  const [newPassword, setNewPassword] = useState("");
  const [pendingAccessToken, setPendingAccessToken] = useState("");
  const [availableWorkspaces, setAvailableWorkspaces] = useState<Array<{ id: string; name: string; slug: string; role: string }>>([]);
  const [members, setMembers] = useState<Array<{ user_id: string; email: string; display_name: string | null; role: string }>>([]);
  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState("member");
  const [policyFile, setPolicyFile] = useState<File | null>(null);
  const [policyContent, setPolicyContent] = useState("");
  const [policySource, setPolicySource] = useState<{ key: string; filename: string; mediaType: string } | null>(null);
  const [policyTitle, setPolicyTitle] = useState("");
  const [policyKey, setPolicyKey] = useState("");
  const [policyEffectiveFrom, setPolicyEffectiveFrom] = useState(new Date().toISOString().slice(0, 10));
  const [policyRecords, setPolicyRecords] = useState<Array<{ id: string; title: string; policy_key: string; version: number; status: string; source_filename?: string | null }>>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [cases, setCases] = useState<InvoiceCase[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrder[]>([]);
  const [reviews, setReviews] = useState<Record<string, ReviewStatus["state"]>>({});
  const [activity, setActivity] = useState<WorkspaceAuditEvent[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState("");
  const [expandedCaseId, setExpandedCaseId] = useState("");
  const currentCaseId = routeCaseId || selectedCaseId;
  const canWrite = session?.role === "admin" || session?.role === "member";
  const [detail, setDetail] = useState<DetailState>(emptyDetail);
  const [fieldEdits, setFieldEdits] = useState<Record<string, string>>({});
  const [invoiceLines, setInvoiceLines] = useState<InvoiceLineDraft[]>([]);
  const [procurementLines, setProcurementLines] = useState<ProcurementDraftLine[]>([]);
  const [selectedPoId, setSelectedPoId] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadType, setUploadType] = useState<"invoice" | "purchase_order" | "goods_receipt">("purchase_order");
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

  const refreshAdminData = useCallback(async () => {
    if (!session) return;
    try {
      const myMembership = await apiRequest<{ role: string }>(session, "/membership");
      if (session.role !== myMembership.role) setSession((current) => current ? { ...current, role: myMembership.role } : current);
      if (myMembership.role !== "admin") return;
      const [nextMembers, nextPolicies] = await Promise.all([
        apiRequest<typeof members>(session, "/members"),
        apiRequest<typeof policyRecords>(session, "/policies"),
      ]);
      setMembers(nextMembers);
      setPolicyRecords(nextPolicies);
    } catch { /* A failed membership lookup does not grant management controls. */ }
  }, [session]);

  // This effect loads tenant admin data after Cognito session hydration.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { void refreshAdminData(); }, [refreshAdminData]);

  useEffect(() => {
    try {
      const saved = sessionStorage.getItem(SESSION_KEY);
      if (saved) {
        const parsed = JSON.parse(saved) as LocalSession;
        // Hydrate the client-only local session after the server-rendered shell mounts.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        if (parsed.tenantId && parsed.userId) setSession(parsed);
        else if (parsed.tenantId && parsed.email) {
          void currentAccessToken().then((accessToken) => {
            if (accessToken) setSession({ ...parsed, accessToken });
            else sessionStorage.removeItem(SESSION_KEY);
          });
        }
      }
    } catch {
      sessionStorage.removeItem(SESSION_KEY);
    }
    setSessionReady(true);
  }, []);

  useEffect(() => {
    if (session?.accessToken && session.email) {
      const { tenantId: activeTenantId, email: activeEmail, role } = session;
      sessionStorage.setItem(SESSION_KEY, JSON.stringify({ tenantId: activeTenantId, email: activeEmail, role }));
    }
  }, [session]);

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
    if (!session || page !== "activity") return;
    let active = true;
    apiRequest<WorkspaceAuditEvent[]>(session, "/audit-events?limit=100")
      .then((events) => { if (active) setActivity(events); })
      .catch((error) => { if (active) setWorkspaceError(errorMessage(error)); });
    return () => { active = false; };
  }, [page, session]);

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
      const extractedLines = parseLineItems(values.line_items);
      setProcurementLines(extractedLines);
      setInvoiceLines(
        extractedLines.length
          ? extractedLines.map((line, index) => ({
              line_number: index + 1,
              item_code: "",
              description: line.description,
              quantity: line.quantity,
              unit_price: line.unit_price,
              amount: line.amount,
            }))
          : [{
              line_number: 1,
              item_code: "",
              description: values.vendor_name || "Invoice line item",
              quantity: "1",
              unit_price: values.subtotal ?? "",
              amount: values.subtotal ?? "",
            }],
      );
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
  const selectedCase = cases.find((invoiceCase) => invoiceCase.id === currentCaseId);
  const selectedVendor = vendors.find((vendor) => vendor.id === selectedCase?.vendor_id);
  const selectedPo =
    purchaseOrders.find((order) => order.id === selectedPoId) ??
    purchaseOrders.find((order) => order.number === detail.extraction?.effective_data?.purchase_order_number);
  const updateProcurementLine = (index: number, field: keyof ProcurementDraftLine, value: string) => {
    setProcurementLines((current) => current.map((line, row) => row === index ? { ...line, [field]: value } : line));
  };
  const addProcurementLine = () => setProcurementLines((current) => [
    ...current,
    { description: "", quantity: "", unit_price: "", amount: "", received_quantity: "", purchase_order_line_id: "" },
  ]);
  const reviewState = detail.review?.state ?? "awaiting_analysis";
  const latestAnalysis = detail.analyses[0] ?? null;
  const extractionValues = detail.extraction?.effective_data ?? {};
  const documentsByCase = useMemo(() => {
    const grouped = new Map<string, DocumentRecord[]>();
    for (const document of documents) {
      const caseDocuments = grouped.get(document.case_id);
      if (caseDocuments) caseDocuments.push(document);
      else grouped.set(document.case_id, [document]);
    }
    return grouped;
  }, [documents]);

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

  const signInCognito = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setGlobalError("");
    try {
      const result = await authenticate(email.trim(), password);
      const token = result.getAccessToken().getJwtToken();
      const workspaces = await apiRequestGlobal<typeof availableWorkspaces>(token, "/workspaces");
      setPendingAccessToken(token);
      sessionStorage.setItem(SESSION_KEY, JSON.stringify({ email: email.trim() }));
      setAvailableWorkspaces(workspaces);
      if (workspaces.length === 0) setAuthMode("workspace");
      else if (workspaces.length === 1) setSession({ tenantId: workspaces[0].id, role: workspaces[0].role, email: email.trim(), accessToken: token });
      else setAuthMode("select-workspace");
    } catch (error) {
      if (error instanceof Error && error.message === "NEW_PASSWORD_REQUIRED") {
        setAuthMode("new-password");
        setGlobalError("Set a new password to finish accepting your invitation.");
      } else setGlobalError(errorMessage(error));
    }
  };

  const completeInviteSignin = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    try {
      const result = await authenticate(email.trim(), password, newPassword);
      const token = result.getAccessToken().getJwtToken();
      const workspaces = await apiRequestGlobal<typeof availableWorkspaces>(token, "/workspaces");
      setPendingAccessToken(token);
      setAvailableWorkspaces(workspaces);
      if (workspaces.length === 1) setSession({ tenantId: workspaces[0].id, role: workspaces[0].role, email: email.trim(), accessToken: token });
      else if (workspaces.length > 1) setAuthMode("select-workspace");
      else setGlobalError("Your invitation was accepted, but the workspace membership has not been provisioned.");
    } catch (error) { setGlobalError(errorMessage(error)); }
  };

  const createWorkspace = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    try {
      const workspace = await apiRequestGlobal<{ id: string; role: string }>(pendingAccessToken, "/workspaces", { method: "POST", body: JSON.stringify({ name: workspaceName.trim(), slug: workspaceName.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") }) });
      setSession({ tenantId: workspace.id, role: workspace.role, email, accessToken: pendingAccessToken });
    } catch (error) { setGlobalError(errorMessage(error)); }
  };

  const submitSignup = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    try { await register(email.trim(), password); setAuthMode("confirm"); setGlobalError(""); }
    catch (error) { setGlobalError(errorMessage(error)); }
  };

  const submitConfirmation = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    try { await confirmRegistration(email.trim(), confirmationCode.trim()); setAuthMode("signin"); setGlobalError("Email confirmed. Sign in to create your workspace."); }
    catch (error) { setGlobalError(errorMessage(error)); }
  };

  const selectWorkspace = (workspace: (typeof availableWorkspaces)[number]) => {
    setSession({ tenantId: workspace.id, role: workspace.role, email, accessToken: pendingAccessToken });
  };

  const inviteWorkspaceMember = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!session) return;
    await apiRequest(session, "/members/invitations", { method: "POST", body: JSON.stringify({ email: memberEmail, role: memberRole }) });
    setMemberEmail("");
    await refreshAdminData();
  };

  const updateWorkspaceMember = async (member: (typeof members)[number], role: string) => {
    if (!session) return;
    await apiRequest(session, `/members/${member.user_id}`, { method: "PATCH", body: JSON.stringify({ role }) });
    await refreshAdminData();
  };

  const removeWorkspaceMember = async (member: (typeof members)[number]) => {
    if (!session) return;
    await apiRequest(session, `/members/${member.user_id}`, { method: "DELETE" });
    await refreshAdminData();
  };

  const previewPolicyFile = async () => {
    if (!session || !policyFile) return;
    const form = new FormData();
    form.set("file", policyFile);
    const preview = await apiRequest(session, "/policies/upload-preview", { method: "POST", body: form }) as { content: string; filename: string; media_type: string; source_object_key: string };
    setPolicyContent(preview.content);
    setPolicySource({ key: preview.source_object_key, filename: preview.filename, mediaType: preview.media_type });
    setPolicyTitle(preview.filename.replace(/\.[^.]+$/, ""));
    setPolicyKey(preview.filename.replace(/\.[^.]+$/, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""));
  };

  const createPolicyDraft = async () => {
    if (!session || !policySource) return;
    await apiRequest(session, "/policies", { method: "POST", body: JSON.stringify({ policy_key: policyKey, title: policyTitle, content: policyContent, effective_from: policyEffectiveFrom, source_reference: policySource.filename, source_object_key: policySource.key, source_filename: policySource.filename, source_media_type: policySource.mediaType }) });
    setPolicyFile(null); setPolicySource(null); setPolicyContent("");
    await refreshAdminData();
  };

  const approvePolicy = async (policyId: string) => {
    if (!session) return;
    await apiRequest(session, `/policies/${policyId}/approve`, { method: "POST" });
    await refreshAdminData();
  };

  const signOut = () => {
    if (session?.accessToken) signOutCognito();
    sessionStorage.removeItem(SESSION_KEY);
    setSession(null);
    setSelectedCaseId("");
    router.push("/");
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
    setShowCaseComposer(false);
    router.push(`/cases/${invoiceCase.id}`);
    setNotice("Procurement case created. Upload its PO when available to begin the workflow.");
  };

  const uploadInvoice = async () => {
    if (!session || !currentCaseId || !uploadFile) return;
    if (uploadFile.size > 20 * 1024 * 1024) throw new Error("Files must be 20 MiB or smaller.");
    const extension = uploadFile.name.split(".").pop()?.toLowerCase();
    const mediaType =
      uploadFile.type ||
      ({ pdf: "application/pdf", jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png" }[
        extension ?? ""
      ] ?? "");
    if (!mediaType) throw new Error("Choose a PDF, JPG or PNG invoice.");
    const target = await apiRequest<UploadTarget>(session, `/cases/${currentCaseId}/documents`, {
      method: "POST",
      body: JSON.stringify({
        filename: uploadFile.name,
        media_type: mediaType,
        byte_size: uploadFile.size,
        document_type: uploadType,
      }),
    });
    let uploaded: Response;
    try {
      uploaded = await fetch(target.upload_url, {
        method: "PUT",
        headers: target.required_headers,
        body: uploadFile,
      });
    } catch {
      throw new Error("Could not reach private file storage. Check the app's S3 CORS origin and your connection, then retry.");
    }
    if (!uploaded.ok) throw new Error(`Private file storage rejected the upload (HTTP ${uploaded.status}). Retry or contact your administrator.`);
    await apiRequest(session, `/documents/${target.document_id}/complete`, { method: "POST" });
    setUploadFile(null);
    router.push(
      uploadType === "invoice"
        ? `/reviews/${target.document_id}`
        : `/cases/${currentCaseId}/${target.document_id}`,
    );
    setNotice(`${uploadType === "invoice" ? "Invoice" : uploadType === "purchase_order" ? "Purchase order" : "Goods receipt"} uploaded. OCR is running; verify extracted details before saving procurement evidence.`);
    await refreshWorkspace();
  };

  const saveVerifiedProcurement = async () => {
    if (!session || !selectedDocument || !detail.extraction || !selectedCase) return;
    const values = fieldEdits;
    if (values.document_type !== selectedDocument.document_type) {
      throw new Error("The OCR document type does not match the selected upload type. Check the source or select the correct type.");
    }
    await saveCorrections();
    const parseDate = (value: string) => {
      const match = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(value.trim());
      return match ? `${match[3]}-${match[2].padStart(2, "0")}-${match[1].padStart(2, "0")}` : value || null;
    };
    if (selectedDocument.document_type === "purchase_order") {
      const vendor = (selectedCase.vendor_id || caseVendorId)
        ? vendors.find((item) => item.id === (selectedCase.vendor_id || caseVendorId))
        : vendors.find((item) => item.gstin && item.gstin === values.vendor_gstin) ?? vendors.find((item) => item.name.toLowerCase() === (values.vendor_name ?? "").toLowerCase());
      if (!vendor) throw new Error("Add or link the supplier to this case before saving the verified PO.");
      const lines = procurementLines.map((line, index) => {
        const quantity = Number(line.quantity);
        const unitPrice = Number(line.unit_price);
        const amount = Number(line.amount || (quantity * unitPrice).toFixed(2));
        if (!line.description.trim() || quantity <= 0 || unitPrice < 0 || amount < 0) {
          throw new Error(`Verify description, quantity and unit price for PO line ${index + 1}.`);
        }
        return { line_number: index + 1, description: line.description.trim(), quantity: line.quantity, unit_price: line.unit_price, amount: line.amount || (quantity * unitPrice).toFixed(2) };
      });
      if (!values.document_number || !lines.length) throw new Error("Verify the PO number and add at least one line item.");
      const order = await apiRequest<PurchaseOrder>(session, "/purchase-orders", { method: "POST", body: JSON.stringify({ number: values.document_number, vendor_id: vendor.id, case_id: selectedCase.id, order_date: parseDate(values.document_date ?? ""), lines }) });
      await apiRequest<DocumentRecord>(session, `/documents/${selectedDocument.id}/verify`, { method: "POST" });
      setSelectedPoId(order.id);
      await refreshWorkspace();
      setNotice(`Verified PO ${order.number} saved. Upload its GRN when goods are received.`);
    } else if (selectedDocument.document_type === "goods_receipt") {
      const order = purchaseOrders.find((item) => item.number.toLowerCase() === (values.purchase_order_number ?? "").toLowerCase());
      if (!order) throw new Error("The extracted PO number does not match a saved PO. Upload and verify that PO first.");
      const lines = procurementLines.map((item, index) => {
        const match = order.lines.find((line) => line.id === item.purchase_order_line_id)
          ?? order.lines.find((line) => line.description.toLowerCase() === item.description.toLowerCase());
        const received = Number(item.received_quantity || item.quantity);
        if (!match || received <= 0) throw new Error(`Match GRN line ${index + 1} to a PO line and verify received quantity.`);
        return { purchase_order_line_id: match.id, received_quantity: item.received_quantity || item.quantity };
      });
      if (!values.document_number || !lines.length) throw new Error("Verify the GRN number and add at least one received line.");
      await apiRequest(session, `/purchase-orders/${order.id}/goods-receipts`, { method: "POST", body: JSON.stringify({ number: values.document_number, receipt_date: parseDate(values.document_date ?? ""), lines }) });
      await apiRequest<DocumentRecord>(session, `/documents/${selectedDocument.id}/verify`, { method: "POST" });
      setSelectedPoId(order.id);
      await refreshWorkspace();
      setNotice(`Verified GRN ${values.document_number} saved against PO ${order.number}.`);
    }
  };

  const saveCorrections = async () => {
    if (!session || !selectedDocumentId || !detail.extraction) return;
    const original = detail.extraction.effective_data ?? {};
    const lineItemsValue = selectedDocument?.document_type === "invoice"
      ? JSON.stringify(invoiceLines.map(({ description, quantity, unit_price, amount, item_code }) => ({ description, quantity, unit_price, amount, item_code: item_code || null })))
      : JSON.stringify(procurementLines.map((line) => ({ description: line.description, quantity: line.quantity, unit_price: line.unit_price || null, amount: line.amount || null, received_quantity: line.received_quantity || null, purchase_order_line_id: line.purchase_order_line_id || null })));
    const changed = EXTRACTION_FIELDS.filter(([key]) => key === "line_items" ? lineItemsValue !== (original[key] ?? "[]") : (fieldEdits[key] ?? "") !== (original[key] ?? ""));
    if (!changed.length) {
      setNotice("All extracted fields already match the saved values.");
      return;
    }
    for (const [field] of changed) {
      await apiRequest(session, `/documents/${selectedDocumentId}/extractions/${detail.extraction.id}/corrections/${field}`, {
        method: "POST",
        body: JSON.stringify({ value: field === "line_items" ? lineItemsValue : fieldEdits[field] || null }),
      });
    }
    setNotice(`${changed.length} correction${changed.length === 1 ? "" : "s"} saved. Rerun checks before analysis.`);
  };

  const deleteDocument = async (document: DocumentRecord) => {
    if (!session || !window.confirm(`Delete ${document.filename}? Its private source file will be removed.`)) return;
    await apiRequest(session, `/documents/${document.id}`, { method: "DELETE" });
    if (selectedDocumentId === document.id) router.push(`/cases/${document.case_id}`);
    setNotice("Document and its private source file deleted.");
  };

  const deleteCase = async (invoiceCase: InvoiceCase) => {
    if (!session || !window.confirm("Delete this case and its uploaded documents?")) return;
    await apiRequest(session, `/cases/${invoiceCase.id}`, { method: "DELETE" });
    if (currentCaseId === invoiceCase.id) router.push("/cases");
    setSelectedCaseId((current) => current === invoiceCase.id ? "" : current);
    setExpandedCaseId((current) => current === invoiceCase.id ? "" : current);
    setNotice("Case and its uploaded documents deleted.");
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
    if (!session || !selectedPo || !selectedPo.lines.length || !window.confirm("This records the full ordered quantity for every PO line as another receipt. If a GRN is already recorded, cancel to avoid double-counting received quantities.")) return;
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
    const analysis = await apiRequest<AnalysisRun>(session, `/documents/${selectedDocumentId}/analysis`, {
      method: "POST",
      body: JSON.stringify({ user_notes: analysisNotes || null }),
    });
    if (analysis.status !== "completed") {
      setGlobalError(`Analysis failed: ${analysis.failure_code ?? "The report could not be verified."}`);
      return;
    }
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
            {process.env.NEXT_PUBLIC_COGNITO_CLIENT_ID ? <>
              <Badge tone="green">SECURE SIGN IN</Badge>
              {authMode === "workspace" ? <>
                <h2>Create your workspace</h2><p className="muted">Your verified account will become the first workspace admin.</p>
                {globalError && <div className="alert alert-error" role="alert">{globalError}</div>}
                <form className="form-stack" onSubmit={createWorkspace}><label className="field"><span>Company or workspace name</span><input required minLength={2} value={workspaceName} onChange={(event) => setWorkspaceName(event.target.value)} /></label><button className="button button-primary button-full" type="submit">Create workspace</button></form>
              </> : authMode === "select-workspace" ? <>
                <h2>Choose a workspace</h2><div className="form-stack">{availableWorkspaces.map((workspace) => <button key={workspace.id} className="button button-secondary button-full" type="button" onClick={() => selectWorkspace(workspace)}>{workspace.name} · {workspace.role}</button>)}</div>
              </> : authMode === "confirm" ? <>
                <h2>Verify your email</h2><p className="muted">Enter the confirmation code sent to {email}.</p>
                {globalError && <div className="alert alert-error" role="alert">{globalError}</div>}
                <form className="form-stack" onSubmit={submitConfirmation}><label className="field"><span>Email confirmation code</span><input required autoComplete="one-time-code" value={confirmationCode} onChange={(event) => setConfirmationCode(event.target.value)} /></label><button className="button button-primary button-full" type="submit">Confirm email</button></form>
              </> : authMode === "new-password" ? <>
                <h2>Finish your invitation</h2><p className="muted">Choose a permanent password for your account.</p>
                {globalError && <div className="alert alert-error" role="alert">{globalError}</div>}
                <form className="form-stack" onSubmit={completeInviteSignin}><label className="field"><span>Invitation email</span><input required type="email" value={email} onChange={(event) => setEmail(event.target.value)} /></label><label className="field"><span>Temporary password</span><input required type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></label><label className="field"><span>New password</span><input required minLength={12} type="password" autoComplete="new-password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} /></label><button className="button button-primary button-full" type="submit">Set password and sign in</button></form>
              </> : <>
                <h2>{authMode === "signup" ? "Create your account" : "Sign in to FinGuard"}</h2>
                <p className="muted">{authMode === "signup" ? "Verify your email, then create a workspace." : "Use your organization’s Cognito account."}</p>
                {globalError && <div className="alert alert-error" role="alert">{globalError}</div>}
                <form className="form-stack" onSubmit={authMode === "signup" ? submitSignup : signInCognito}><label className="field"><span>Email</span><input required type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} /></label><label className="field"><span>Password</span><input required type="password" autoComplete={authMode === "signup" ? "new-password" : "current-password"} value={password} onChange={(event) => setPassword(event.target.value)} minLength={12} /></label><button className="button button-primary button-full" type="submit">{authMode === "signup" ? "Create account" : "Sign in"}</button></form>
                <button className="text-button" type="button" onClick={() => { setAuthMode(authMode === "signup" ? "signin" : "signup"); setGlobalError(""); }}>{authMode === "signup" ? "Already registered? Sign in" : "New to FinGuard? Create an account"}</button>
              </>}
            </> : <>
              <Badge tone="blue">LOCAL DEVELOPMENT</Badge><h2>Sign in to your workspace</h2><p className="muted">Use an existing local user and tenant UUID provisioned in your database.</p>
              {globalError && <div className="alert alert-error" role="alert">{globalError}</div>}
              <form className="form-stack" onSubmit={signIn}><label className="field"><span>Tenant ID</span><input required autoComplete="off" placeholder="00000000-0000-4000-8000-000000000001" value={tenantId} onChange={(event) => setTenantId(event.target.value)} /></label><label className="field"><span>User ID</span><input required autoComplete="off" placeholder="00000000-0000-4000-8000-000000000002" value={userId} onChange={(event) => setUserId(event.target.value)} /></label><button className="button button-primary button-full" type="submit">Open workspace <Icon name="arrow" size={16} /></button></form>
            </>}
          </div>
          <span className="login-copyright">FinGuard · Private by design</span>
        </div>
      </main>
    );
  }

  const statusTone = (value: string): string => {
    if (["approved", "passed", "matched", "stored", "verified"].includes(value)) return "green";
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
  const pageTitles: Record<WorkspacePage, string> = {
    dashboard: "Dashboard",
    cases: "Cases",
    reviews: "Reviews",
    admin: "Administration",
    activity: "Activity",
  };
  const pageDescriptions: Record<WorkspacePage, string> = {
    dashboard: "A clear view of procurement work that needs attention.",
    cases: "Upload purchase orders, receipts and invoices as they arrive.",
    reviews: "Review invoice evidence and make the required human decision.",
    admin: "Manage workspace access and approved company policies.",
    activity: "Recent changes and decisions across this workspace.",
  };
  const reviewDocuments = documents.filter((document) => document.document_type === "invoice");
  const openDocument = (document: DocumentRecord) => {
    setExpandedCaseId(document.case_id);
    setCaseVendorId(cases.find((invoiceCase) => invoiceCase.id === document.case_id)?.vendor_id ?? "");
    setSelectedPoId("");
    setInvoiceLines([]);
    router.push(
      document.document_type === "invoice"
        ? `/reviews/${document.id}`
        : `/cases/${document.case_id}/${document.id}`,
    );
  };

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand"><span className="brand-mark">F</span><span>FinGuard</span></div>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Main navigation">
          <Link href="/dashboard" aria-current={page === "dashboard" ? "page" : undefined} className={`nav-item ${page === "dashboard" ? "active" : ""}`}><Icon name="grid" />Dashboard</Link>
          <Link href="/cases" aria-current={page === "cases" ? "page" : undefined} className={`nav-item ${page === "cases" ? "active" : ""}`}><Icon name="file" />Cases<span className="nav-count">{cases.length}</span></Link>
          <Link href="/reviews" aria-current={page === "reviews" ? "page" : undefined} className={`nav-item ${page === "reviews" ? "active" : ""}`}><Icon name="shield" />Reviews{currentCounts.reviews > 0 && <span className="nav-count attention">{currentCounts.reviews}</span>}</Link>
          {session.role === "admin" && <Link href="/admin" aria-current={page === "admin" ? "page" : undefined} className={`nav-item ${page === "admin" ? "active" : ""}`}><Icon name="settings" />Admin</Link>}
          <Link href="/activity" aria-current={page === "activity" ? "page" : undefined} className={`nav-item ${page === "activity" ? "active" : ""}`}><Icon name="clock" />Activity</Link>
        </nav>
        <div className="sidebar-bottom">
          <button className="account-button" onClick={signOut} type="button" aria-label="Sign out">
            <span className="avatar">{(session.email ?? session.userId ?? "U").slice(0, 1).toUpperCase()}</span>
            <span className="account-copy"><strong>{session.email ?? "Local user"}</strong><small>{session.role ?? (session.userId ? shortId(session.userId) : "Workspace member")}</small></span>
            <Icon name="logout" size={16} />
          </button>
        </div>
      </aside>

      <section className="main-column">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-sep">/</span><strong>{pageTitles[page]}</strong></div>
          <div className="topbar-right"><span className="tenant-chip"><span className="tenant-dot" />Workspace <b>{shortId(session.tenantId)}</b></span>{(page === "dashboard" || page === "cases") && <button className="button button-primary button-sm" onClick={() => setShowCaseComposer(true)} type="button"><Icon name="plus" size={15} />New case</button>}</div>
        </header>

        <div className="page-content">
          {globalError && <div className="alert alert-error" role="alert"><span>{globalError}</span><button aria-label="Dismiss error" onClick={() => setGlobalError("")}>×</button></div>}
          {notice && <div className="alert alert-success" role="status"><span>{notice}</span><button aria-label="Dismiss notice" onClick={() => setNotice("")}>×</button></div>}

          <div className="page-heading">
            <div><span className="eyebrow">AP OPERATIONS · INDIA</span><h1>{pageTitles[page]}</h1><p>{pageDescriptions[page]}</p></div>
          </div>

          {workspaceError && <div className="alert alert-error" role="alert">{workspaceError}</div>}

          {page === "dashboard" && <div className="metrics-grid">
            <Metric label="Procurement cases" value={currentCounts.cases} note="PO → GRN → invoice" icon="grid" tone="violet" />
            <Metric label="Documents" value={currentCounts.documents} note="All supported files" icon="file" tone="blue" />
            <Metric label="Processing" value={currentCounts.processing} note="Waiting for OCR" icon="clock" tone="amber" />
            <Metric label="Awaiting review" value={currentCounts.reviews} note="Human decision required" icon="shield" tone="green" />
          </div>}

          {(page === "dashboard" || page === "cases") && showCaseComposer && (
            <section className="composer-card" aria-labelledby="new-case-title">
              <div className="composer-heading"><div><span className="eyebrow">START A WORKFLOW</span><h2 id="new-case-title">Create procurement case</h2><p>Open the case when the PO is available. Add documents as the transaction progresses.</p></div><button className="icon-button" aria-label="Close" onClick={() => setShowCaseComposer(false)}>×</button></div>
              <div className="composer-grid">
                <label className="field"><span>Supplier <small>Optional; link after verifying the PO</small></span><select value={caseVendorId} onChange={(event) => setCaseVendorId(event.target.value)}><option value="">Select later</option>{vendors.map((vendor) => <option key={vendor.id} value={vendor.id}>{vendor.name}{vendor.gstin ? ` · ${vendor.gstin}` : ""}</option>)}</select></label>
                <div className="inline-action"><button className="text-button" type="button" onClick={() => setShowVendorComposer((value) => !value)}><Icon name="plus" size={15} />Add supplier</button><button className="button button-primary" type="button" disabled={!!busy} onClick={() => void runAction("case", createCase)}>Create case</button></div>
              </div>
              {showVendorComposer && <div className="nested-form"><label className="field"><span>Supplier name</span><input value={vendorName} onChange={(event) => setVendorName(event.target.value)} placeholder="Example Industrial Supplies" /></label><label className="field"><span>GSTIN <small>Optional</small></span><input maxLength={15} value={vendorGstin} onChange={(event) => setVendorGstin(event.target.value.toUpperCase())} placeholder="27ABCDE1234F1Z5" /></label><button className="button button-secondary" type="button" disabled={!vendorName.trim() || !!busy} onClick={() => void runAction("vendor", addVendor)}>Save supplier</button></div>}
              {!vendors.length && <p className="inline-note">Add a supplier before creating an invoice case.</p>}
            </section>
          )}

          {page === "dashboard" && <section className="dashboard-card panel">
            <div className="panel-heading"><div><h2>Work in progress</h2><p>Open a document to continue extraction verification or invoice review.</p></div><Link className="button button-secondary button-sm" href="/cases">View cases</Link></div>
            {documents.length ? <div className="dashboard-documents">{documents.slice(0, 5).map((document) => <button className="dashboard-document" key={document.id} type="button" onClick={() => openDocument(document)}><span className="file-icon"><Icon name="file" size={17} /></span><span><strong>{fieldFromFilename(document.filename, "Document")}</strong><small>{document.document_type.replaceAll("_", " ")} · {dateLabel(document.created_at)}</small></span><Badge tone={statusTone(document.failure_code ? "failed" : document.status)}>{document.failure_code ? "Failed" : labelStatus(document.status)}</Badge></button>)}</div> : <div className="empty-state"><span className="empty-icon"><Icon name="file" size={22} /></span><strong>No cases yet</strong><span>Create a case to start with a purchase order.</span></div>}
          </section>}

          {page === "cases" && <div className="content-grid">
            <section className="panel invoice-panel" id="invoices">
              <div className="panel-heading"><div><h2>Cases ({cases.length})</h2><p>Expand a case to open or delete its documents.</p></div></div>
              {dashboardLoading && !cases.length ? <div className="empty-state"><span className="loading-ring" />Loading cases…</div> : cases.length === 0 ? <div className="empty-state"><span className="empty-icon"><Icon name="file" size={22} /></span><strong>No cases yet</strong><span>Create a procurement case and upload the PO to start.</span></div> : <div className="case-list">{cases.map((invoiceCase) => {
                const caseDocs = documentsByCase.get(invoiceCase.id) ?? [];
                const isExpanded = (expandedCaseId || routeCaseId) === invoiceCase.id;
                const vendor = vendors.find((item) => item.id === invoiceCase.vendor_id);
                return <article className={`case-card ${isExpanded ? "expanded" : ""}`} key={invoiceCase.id}>
                  <div className="case-card-heading">
                    <button className="case-expand" type="button" aria-expanded={isExpanded} onClick={() => { setExpandedCaseId(isExpanded ? "" : invoiceCase.id); router.push(isExpanded ? "/cases" : `/cases/${invoiceCase.id}`); }}>
                    <span className="case-expand-mark" aria-hidden="true">{isExpanded ? "−" : "+"}</span>
                      <span className="case-heading-copy"><strong>{vendor?.name ?? "Unlinked supplier"}</strong><small>Case {shortId(invoiceCase.id)} · {caseDocs.length} document{caseDocs.length === 1 ? "" : "s"}</small></span>
                      <Badge tone={invoiceCase.status === "open" ? "blue" : "neutral"}>{labelStatus(invoiceCase.status)}</Badge>
                    </button>
                    {canWrite && <button className="button button-danger-outline button-sm" type="button" disabled={!!busy} onClick={() => void runAction("case-delete", () => deleteCase(invoiceCase))}>Delete case</button>}
                  </div>
                  {isExpanded && <div className="case-document-list">{caseDocs.length ? caseDocs.map((document) => {
                    const review = reviews[document.id] ?? "awaiting_analysis";
                    const processing = document.document_type === "invoice" ? review : document.verified_at ? "verified" : document.status === "stored" ? "needs_verification" : document.status;
                    return <div className={`case-document-row ${selectedDocumentId === document.id ? "selected" : ""}`} key={document.id}>
                      <button type="button" className="case-document-open" onClick={() => openDocument(document)}><span className="file-icon"><Icon name="file" size={16} /></span><span><strong>{document.document_type === "purchase_order" ? "PO" : document.document_type === "goods_receipt" ? "GRN" : "Invoice"}: {fieldFromFilename(document.filename, "Document")}</strong><small>{dateLabel(document.created_at)}</small></span><Badge tone={statusTone(processing)}>{labelStatus(processing)}</Badge></button>
                      {canWrite && <button className="button button-danger-outline button-sm" type="button" disabled={!!busy} onClick={() => void runAction("document-delete", () => deleteDocument(document))}>Delete</button>}
                    </div>;
                  }) : <div className="empty-inline case-empty">No documents uploaded to this case.</div>}</div>}
                </article>;
              })}</div>}
            </section>

            <aside className="panel side-panel">
              <div className="panel-heading compact"><div><h2>Upload a document</h2><p>Recommended order: PO → GRN → invoice.</p></div></div>
              <div className="upload-card">
                <div className="upload-heading"><div><strong>Upload and verify as documents arrive</strong><small>PDF, JPG or PNG · up to 20 MiB</small></div></div>
                <label className="field upload-case"><span>Invoice case</span><select value={currentCaseId} onChange={(event) => { setSelectedCaseId(event.target.value); router.push(event.target.value ? `/cases/${event.target.value}` : "/cases"); }}><option value="">Select case</option>{cases.map((invoiceCase) => <option key={invoiceCase.id} value={invoiceCase.id}>{shortId(invoiceCase.id)} · {vendors.find((vendor) => vendor.id === invoiceCase.vendor_id)?.name ?? "Unlinked supplier"}</option>)}</select></label>
                <label className="field"><span>Document type</span><select value={uploadType} onChange={(event) => setUploadType(event.target.value as typeof uploadType)}><option value="purchase_order">Purchase order</option><option value="goods_receipt">Goods receipt (GRN)</option><option value="invoice">Supplier invoice</option></select></label>
                <label className="upload-input"><Icon name="upload" size={15} /><span>{uploadFile?.name ?? `Choose ${uploadType === "purchase_order" ? "PO" : uploadType === "goods_receipt" ? "GRN" : "invoice"} file`}</span><input type="file" accept="application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png" onChange={(event) => setUploadFile(event.target.files?.[0] ?? null)} /></label>
                <div className="upload-actions"><button className="button button-primary button-sm" type="button" disabled={!uploadFile || !currentCaseId || !!busy} onClick={() => void runAction("upload", uploadInvoice)}><Icon name="upload" size={14} />{busy === "upload" ? "Uploading…" : "Upload securely"}</button></div>
                <a className="synthetic-link" href="/demo-invoice.pdf" download><Icon name="file" size={13} />Download synthetic demo invoice</a>
              </div>
            </aside>
          </div>}

          {page === "reviews" && <section className="panel reviews-list">
            <div className="panel-heading"><div><h2>Invoice reviews</h2><p>{reviewDocuments.length} invoices in this workspace</p></div></div>
            {reviewDocuments.length ? <div className="review-queue">{reviewDocuments.map((document) => <button className="review-queue-row" type="button" key={document.id} onClick={() => openDocument(document)}><span className="file-icon"><Icon name="file" size={17} /></span><span className="review-queue-copy"><strong>{fieldFromFilename(document.filename, "Invoice")}</strong><small>{vendors.find((vendor) => vendor.id === cases.find((invoiceCase) => invoiceCase.id === document.case_id)?.vendor_id)?.name ?? "Supplier not linked"}</small></span><Badge tone={statusTone(document.failure_code ? "failed" : reviews[document.id] ?? document.status)}>{document.failure_code ? "Failed" : labelStatus(reviews[document.id] ?? document.status)}</Badge><Icon name="arrow" size={16} /></button>)}</div> : <div className="empty-state"><span className="empty-icon"><Icon name="shield" size={22} /></span><strong>No invoices to review</strong><span>Invoices appear here after they are uploaded to a case.</span><Link className="button button-secondary button-sm" href="/cases">Go to cases</Link></div>}
          </section>}

          {page === "admin" && session.role === "admin" && <section className="admin-grid" aria-label="Workspace administration">
            <section className="panel admin-panel"><div className="panel-heading"><div><h2>Workspace members</h2><p>Invite users and manage tenant roles.</p></div></div>
              <form className="member-invite" onSubmit={(event) => { event.preventDefault(); void runAction("member-invite", () => inviteWorkspaceMember(event)); }}><label className="field"><span>Email invitation</span><input required type="email" value={memberEmail} onChange={(event) => setMemberEmail(event.target.value)} /></label><label className="field"><span>Role</span><select value={memberRole} onChange={(event) => setMemberRole(event.target.value)}><option value="member">Member</option><option value="approver">Approver</option><option value="admin">Admin</option></select></label><button className="button button-primary" type="submit">Invite user</button></form>
              <div className="member-list">{members.map((member) => <div className="member-row" key={member.user_id}><span>{member.email}</span><select aria-label={`Role for ${member.email}`} value={member.role} onChange={(event) => void runAction("member-role", () => updateWorkspaceMember(member, event.target.value))}><option value="member">Member</option><option value="approver">Approver</option><option value="admin">Admin</option></select><button className="button button-danger-outline button-sm" type="button" disabled={members.length === 1} onClick={() => void runAction("member-remove", () => removeWorkspaceMember(member))}>Remove</button></div>)}</div>
            </section>
            <section className="panel admin-panel"><div className="panel-heading"><div><h2>Policy library</h2><p>Upload a PDF or DOCX; review extracted text before saving a draft.</p></div></div>
              <label className="upload-input"><Icon name="upload" size={15} /><span>{policyFile?.name ?? "Choose policy PDF or DOCX"}</span><input type="file" accept="application/pdf,.pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.docx" onChange={(event) => { setPolicyFile(event.target.files?.[0] ?? null); setPolicySource(null); }} /></label>
              <button className="button button-secondary button-sm" type="button" disabled={!policyFile || !!busy} onClick={() => void runAction("policy-preview", previewPolicyFile)}>Extract text preview</button>
              {policySource && <div className="policy-editor"><label className="field"><span>Policy title</span><input value={policyTitle} onChange={(event) => setPolicyTitle(event.target.value)} /></label><label className="field"><span>Policy key</span><input value={policyKey} onChange={(event) => setPolicyKey(event.target.value)} /></label><label className="field"><span>Effective from</span><input type="date" value={policyEffectiveFrom} onChange={(event) => setPolicyEffectiveFrom(event.target.value)} /></label><label className="field"><span>Review and edit extracted content</span><textarea rows={8} value={policyContent} onChange={(event) => setPolicyContent(event.target.value)} /></label><button className="button button-primary" type="button" disabled={!policyContent.trim() || !!busy} onClick={() => void runAction("policy-create", createPolicyDraft)}>Save policy draft</button></div>}
              <div className="policy-admin-list">{policyRecords.map((policy) => <div className="member-row" key={policy.id}><span>{policy.title} · v{policy.version} · {policy.status}</span>{policy.status === "draft" && <button className="button button-secondary button-sm" type="button" onClick={() => void runAction("policy-approve", () => approvePolicy(policy.id))}>Approve</button>}</div>)}</div>
            </section>
          </section>}
          {page === "admin" && session.role !== "admin" && <div className="alert alert-error" role="alert">Workspace administration is available to admins only.</div>}

          {(page === "cases" || page === "reviews") && selectedDocument && <section className="review-workspace">
            <div className="review-header">
              <div className="review-title"><Link className="back-link" href={page === "reviews" ? "/reviews" : "/cases"}>← {page === "reviews" ? "All reviews" : "All cases"}</Link><div className="review-document-title"><span className="file-icon large"><Icon name="file" size={18} /></span><div><span className="eyebrow">{selectedDocument.document_type === "purchase_order" ? "PURCHASE ORDER REVIEW" : selectedDocument.document_type === "goods_receipt" ? "GOODS RECEIPT REVIEW" : "INVOICE REVIEW"}</span><h2>{fieldEdits.document_number || selectedDocument.filename}</h2><p>{selectedVendor?.name ?? fieldEdits.vendor_name ?? "Supplier not linked"} <span>·</span> {selectedDocument.document_type === "invoice" ? money(fieldEdits.total_amount) : "Verify extracted details"}</p></div></div></div>
              <div className="review-header-actions"><Badge tone={statusTone(selectedDocument.document_type === "invoice" ? reviewState : detail.extraction?.status === "succeeded" ? "needs_verification" : selectedDocument.status)}>{selectedDocument.document_type === "invoice" ? labelStatus(reviewState) : detail.extraction?.status === "succeeded" ? "Needs verification" : labelStatus(selectedDocument.status)}</Badge>{detail.downloadUrl && <a className="button button-secondary button-sm" href={detail.downloadUrl} target="_blank" rel="noreferrer">View source file <Icon name="arrow" size={14} /></a>}</div>
            </div>

            {selectedDocument.document_type === "invoice" ? <div className="step-strip">
              <Stage label="Upload" done={selectedDocument.status === "stored" || selectedDocument.status === "queued"} active={["uploaded", "queued"].includes(selectedDocument.status)} number="01" />
              <Stage label="Extract" done={detail.extraction?.status === "succeeded"} active={selectedDocument.status === "queued"} number="02" />
              <Stage label="Validate" done={!!detail.validation} active={!!detail.extraction && !detail.validation} number="03" />
              <Stage label="Reconcile" done={!!detail.reconciliation} active={!!detail.validation && !detail.reconciliation} number="04" />
              <Stage label="Human review" done={reviewState === "approved" || reviewState === "rejected"} active={reviewState === "pending"} number="05" />
            </div> : <div className="step-strip"><Stage label="Upload" done={selectedDocument.status === "stored" || selectedDocument.status === "queued"} active={selectedDocument.status === "queued"} number="01" /><Stage label="OCR extract" done={detail.extraction?.status === "succeeded"} active={selectedDocument.status === "queued"} number="02" /><Stage label="Verify and save evidence" done={false} active={detail.extraction?.status === "succeeded"} number="03" /></div>}

            {detailLoading ? <div className="empty-state detail-loading"><span className="loading-ring" />Loading document evidence…</div> : selectedDocument.failure_code ? <div className="alert alert-error">Processing failed: {selectedDocument.failure_code}. Check the worker and retry after resolving the issue.</div> : detail.extraction?.status === "failed" ? <div className="alert alert-error extraction-error"><div><strong>OCR extraction failed</strong><p>{extractionFailureMessage(detail.extraction.failure_code)}</p></div><button className="button button-secondary button-sm" type="button" disabled={!!busy} onClick={() => void runAction("extraction-retry", async () => { if (!session || !selectedDocumentId) return; await apiRequest(session, `/documents/${selectedDocumentId}/extractions/retry`, { method: "POST" }); setNotice("Extraction retry queued. This panel will refresh as it completes."); })}>{busy === "extraction-retry" ? "Retrying…" : "Retry extraction"}</button></div> : detail.extraction?.status === "queued" || detail.extraction?.status === "running" ? <div className="processing-card"><span className="loading-ring" /><div><strong>Extraction is running</strong><p>The worker is processing the uploaded document. This panel refreshes automatically.</p><Badge tone={statusTone(detail.extraction.status)}>{labelStatus(detail.extraction.status)}</Badge></div></div> : selectedDocument.status !== "stored" ? <div className="processing-card"><span className="loading-ring" /><div><strong>Secure processing in progress</strong><p>The worker is checking the uploaded file, extracting fields and redacting OCR text. This panel refreshes automatically.</p><Badge tone={statusTone(selectedDocument.status)}>{labelStatus(selectedDocument.status)}</Badge></div></div> : !detail.extraction ? <div className="alert alert-warning">The document is stored, but no extraction run is available yet. Refresh in a moment or check worker logs.</div> : <div className="review-grid">
              <div className="review-main">
                <section className="panel evidence-panel">
                  <div className="section-heading"><div><span className="section-kicker">01 · SOURCE REVIEW</span><h3>Extracted {selectedDocument.document_type === "purchase_order" ? "PO" : selectedDocument.document_type === "goods_receipt" ? "GRN" : "invoice"} fields</h3><p>Verify values against the original. Saving procurement evidence records your corrections first.</p></div><Badge tone={statusTone(detail.extraction.status)}>{labelStatus(detail.extraction.status)}</Badge></div>
                  {selectedDocument.document_type === "purchase_order" && !selectedCase?.vendor_id && <label className="field"><span>Link supplier to this case</span><select value={caseVendorId} onChange={(event) => setCaseVendorId(event.target.value)}><option value="">Select supplier</option>{vendors.map((vendor) => <option key={vendor.id} value={vendor.id}>{vendor.name}{vendor.gstin ? ` · ${vendor.gstin}` : ""}</option>)}</select></label>}
                  <div className="field-grid">{EXTRACTION_FIELDS.filter(([key]) => !["line_items", "line_description", "quantity", "unit_price", "received_quantity"].includes(key) && (selectedDocument.document_type === "invoice" || (PROCUREMENT_FIELDS[selectedDocument.document_type]?.some((field) => field === key) ?? false))).map(([key, label]) => <label className="field" key={key}><span>{label}{detail.extraction?.field_confidence?.[key] != null && <small>{detail.extraction.field_confidence[key]?.toFixed(0)}% confidence</small>}</span>{key === "document_type" ? <select value={fieldEdits[key] ?? selectedDocument.document_type} onChange={(event) => setFieldEdits((values) => ({ ...values, [key]: event.target.value }))}><option value="purchase_order">Purchase order</option><option value="goods_receipt">Goods receipt (GRN)</option><option value="invoice">Supplier invoice</option></select> : <input value={fieldEdits[key] ?? ""} onChange={(event) => setFieldEdits((values) => ({ ...values, [key]: event.target.value }))} />}</label>)}</div>
                  {selectedDocument.document_type !== "invoice" && <div className="procurement-line-editor"><div className="line-editor-heading"><div><strong>Extracted line items</strong><small>Review every row from the document; edits are retained with the extraction.</small></div><button className="text-button" type="button" onClick={addProcurementLine}><Icon name="plus" size={14} />Add line</button></div>
                    {selectedDocument.document_type === "goods_receipt" && !selectedPo && <div className="alert alert-warning">Upload and verify the referenced PO first so GRN rows can be matched to PO lines.</div>}
                    {procurementLines.map((line, index) => <div className="line-row procurement-review-row" key={`procurement-${index}`}><span className="line-number">{String(index + 1).padStart(2, "0")}</span><input aria-label={`Line ${index + 1} description`} placeholder="Description" value={line.description} onChange={(event) => updateProcurementLine(index, "description", event.target.value)} />{selectedDocument.document_type === "purchase_order" ? <><input aria-label={`Line ${index + 1} quantity`} inputMode="decimal" placeholder="Quantity" value={line.quantity} onChange={(event) => updateProcurementLine(index, "quantity", event.target.value)} /><input aria-label={`Line ${index + 1} unit price`} inputMode="decimal" placeholder="Unit price" value={line.unit_price} onChange={(event) => updateProcurementLine(index, "unit_price", event.target.value)} /><input aria-label={`Line ${index + 1} amount`} inputMode="decimal" placeholder="Amount" value={line.amount} onChange={(event) => updateProcurementLine(index, "amount", event.target.value)} /></> : <><select aria-label={`Match GRN line ${index + 1} to a PO line`} value={line.purchase_order_line_id || selectedPo?.lines.find((poLine) => poLine.description.toLowerCase() === line.description.toLowerCase())?.id || ""} onChange={(event) => updateProcurementLine(index, "purchase_order_line_id", event.target.value)}><option value="">Match PO line</option>{selectedPo?.lines.map((poLine) => <option key={poLine.id} value={poLine.id}>{poLine.description}</option>)}</select><input aria-label={`Line ${index + 1} received quantity`} inputMode="decimal" placeholder="Received qty" value={line.received_quantity} onChange={(event) => updateProcurementLine(index, "received_quantity", event.target.value)} /></>}{procurementLines.length > 1 && <button className="text-button" type="button" aria-label={`Remove line ${index + 1}`} onClick={() => setProcurementLines((current) => current.filter((_, row) => row !== index))}>Remove</button>}</div>)}
                  </div>}
                  <div className="section-actions"><span className="inline-note">Original OCR and uploaded file stay unchanged.</span>{selectedDocument.document_type === "invoice" ? <button className="button button-secondary" type="button" disabled={!!busy} onClick={() => void runAction("corrections", saveCorrections)}>{busy === "corrections" ? "Saving…" : "Save corrections"}</button> : <button className="button button-primary" type="button" disabled={!!busy} onClick={() => void runAction("procurement-save", saveVerifiedProcurement)}>{busy === "procurement-save" ? "Saving…" : selectedDocument.verified_at ? `Save changes and verify ${selectedDocument.document_type === "purchase_order" ? "PO" : "GRN"}` : `Verify and save ${selectedDocument.document_type === "purchase_order" ? "PO" : "GRN"}`}</button>}</div>
                </section>

                {selectedDocument.document_type === "invoice" && <>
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
                </>}
              </div>
              {selectedDocument.document_type === "invoice" && <aside className="review-aside">
                <section className="panel meta-panel"><div className="panel-heading compact"><div><h3>Invoice record</h3><p>Tenant-scoped source data</p></div></div><dl className="meta-list"><div><dt>Supplier</dt><dd>{selectedVendor?.name ?? fieldEdits.vendor_name ?? "—"}</dd></div><div><dt>GSTIN</dt><dd className="mono">{fieldEdits.vendor_gstin || selectedVendor?.gstin || "—"}</dd></div><div><dt>Invoice date</dt><dd>{fieldEdits.document_date || "—"}</dd></div><div><dt>PO reference</dt><dd>{fieldEdits.purchase_order_number || "—"}</dd></div><div><dt>Currency</dt><dd>{fieldEdits.currency || "INR"}</dd></div><div className="meta-total"><dt>Total amount</dt><dd>{money(fieldEdits.total_amount)}</dd></div></dl></section>
                <section className="panel meta-panel"><div className="panel-heading compact"><div><h3>Run history</h3><p>Each source version stays traceable</p></div><span className="history-count">{detail.analyses.length}</span></div>{detail.analyses.length ? <div className="history-list">{detail.analyses.map((analysis) => <div className="history-row" key={analysis.id}><span className={`history-dot ${analysis.id === latestAnalysis?.id ? "current" : ""}`} /><div><strong>{analysis.id === latestAnalysis?.id ? "Current analysis" : "Previous analysis"}</strong><small>{analysis.provider} · {analysis.model}</small></div><Badge tone={statusTone(analysis.status)}>{labelStatus(analysis.status)}</Badge></div>)}</div> : <div className="small-empty">No analysis runs yet.</div>}</section>
                <section className="panel meta-panel audit-panel"><div className="panel-heading compact"><div><h3>Audit history</h3><p>Append-only event sequence</p></div><span className="history-count">{detail.audit.length}</span></div>{detail.audit.length ? <div className="audit-list">{detail.audit.slice().reverse().map((event) => <div className="audit-event" key={event.id}><span className="audit-marker" /><div><strong>{auditTitle(event.event_type, event.details)}</strong><small>Actor {shortId(event.actor_id)} · {dateLabel(event.created_at)}</small>{typeof event.details.reason === "string" && <p>“{event.details.reason}”</p>}</div></div>)}</div> : <div className="small-empty">Analysis, corrections and decisions appear here.</div>}</section>
              </aside>}
            </div>}
          </section>}

          {page === "activity" && <section className="panel activity-panel">
            <div className="panel-heading"><div><h2>Recent workspace activity</h2><p>Showing up to 100 document and membership events.</p></div></div>
            {activity.length ? <div className="activity-list">{activity.map((event) => <article className="activity-row" key={event.id}><span className={`activity-icon ${event.source}`}><Icon name={event.source === "membership" ? "settings" : "file"} size={16} /></span><div className="activity-copy"><strong>{event.event_type.replaceAll("_", " ")}</strong><small>{event.source === "membership" ? "Workspace access" : "Document activity"}{event.document_id ? ` · ${shortId(event.document_id)}` : ""}</small><span>{Object.entries(event.details).filter(([, value]) => typeof value === "string" || typeof value === "number").map(([key, value]) => `${key.replaceAll("_", " ")}: ${String(value)}`).join(" · ")}</span></div><time dateTime={event.created_at}>{dateLabel(event.created_at)}</time></article>)}</div> : <div className="empty-state"><span className="empty-icon"><Icon name="clock" size={22} /></span><strong>No activity yet</strong><span>Document changes and workspace access updates will appear here.</span></div>}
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
    verified: "Verified",
    open: "Open",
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
