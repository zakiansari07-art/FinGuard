export type LocalSession = {
  tenantId: string;
  userId?: string;
  email?: string;
  role?: string;
  accessToken?: string;
};

export type Vendor = { id: string; name: string; gstin: string | null };
export type InvoiceCase = {
  id: string;
  vendor_id: string | null;
  status: string;
};
export type DocumentRecord = {
  id: string;
  case_id: string;
  filename: string;
  document_type: "invoice" | "purchase_order" | "goods_receipt";
  media_type: string | null;
  byte_size: number;
  status: string;
  failure_code: string | null;
  created_at: string;
  verified_at?: string | null;
};
export type UploadTarget = {
  document_id: string;
  status: string;
  upload_url: string;
  required_headers: Record<string, string>;
};
export type Extraction = {
  id: string;
  run_number: number;
  status: string;
  effective_data: Record<string, string | null> | null;
  field_confidence: Record<string, number | null> | null;
  failure_code: string | null;
};
export type Finding = {
  code: string;
  severity: "error" | "warning" | "info";
  field?: string | null;
  message: string;
  evidence: Record<string, unknown>;
};
export type ValidationRun = {
  id: string;
  status: string;
  policy_version: number;
  findings: Finding[];
};
export type ProcurementLine = {
  id: string;
  line_number: number;
  item_code: string | null;
  description: string;
  ordered_quantity: string;
  unit_price: string;
  amount: string;
};
export type PurchaseOrder = {
  id: string;
  vendor_id: string;
  number: string;
  lines: ProcurementLine[];
};
export type ReconciliationRun = {
  id: string;
  purchase_order_id: string | null;
  status: string;
  findings: Finding[];
  evidence_snapshot: Record<string, unknown>;
};
export type AnalysisRun = {
  id: string;
  status: string;
  provider: string;
  model: string;
  failure_code: string | null;
  report: {
    summary?: string;
    summary_evidence_references?: string[];
    validation_status?: string;
    reconciliation_status?: string;
    explanations?: Array<{
      finding_id: string;
      explanation: string;
      evidence_references: string[];
    }>;
    policy_citations?: Array<Record<string, unknown>>;
  } | null;
};
export type AuditEvent = {
  id: string;
  event_order: number;
  analysis_run_id: string | null;
  actor_id: string;
  event_type: string;
  details: Record<string, unknown>;
  created_at: string;
};
export type ReviewStatus = {
  state:
    | "awaiting_analysis"
    | "analysis_failed"
    | "reanalysis_required"
    | "pending"
    | "approved"
    | "rejected";
  analysis: AnalysisRun | null;
  decision: AuditEvent | null;
};

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiRequest<T>(
  session: LocalSession,
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Authorization", session.accessToken ? `Bearer ${session.accessToken}` : `Bearer local:${session.userId}`);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`/api/v1/tenants/${session.tenantId}${path}`, {
      ...options,
      headers,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "FinGuard API is unavailable. Check that the local stack is running.");
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string | Array<{ msg?: string }> };
      if (typeof body.detail === "string") message = body.detail;
      if (Array.isArray(body.detail)) message = body.detail.map((item) => item.msg).join("; ");
    } catch {
      // Keep the useful HTTP status when an error response is not JSON.
    }
    throw new ApiError(response.status, message);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function apiRequestGlobal<T>(accessToken: string, path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${accessToken}`);
  if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api/v1${path}`, { ...options, headers, cache: "no-store" });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) message = body.detail;
    } catch { /* Keep status when the error is not JSON. */ }
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

