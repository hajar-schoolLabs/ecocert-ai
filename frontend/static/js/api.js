/*
 * The only file that talks to the backend.
 * Pages call functions like API.getApplications() and never use fetch() directly.
 */

const API_BASE_URL = window.ECOCERT_API_BASE_URL || "http://localhost:8000";
const TOKEN_KEY = "ecocert_token";

// Every path is defined here, so a future rename is one line.
const ENDPOINTS = {
  register: "/api/auth/register",
  login: "/api/auth/login",
  me: "/api/auth/me",
  forgotPassword: "/api/auth/forgot-password",
  resetPassword: "/api/auth/reset-password",
  changePassword: "/api/auth/change-password",
  myFactory: "/api/factories/me",
  publishedStandards: "/api/standards/published",
  standards: "/api/standards/",
  agents: "/api/agents",
  applications: "/api/applications",
};

/** An API failure. status 0 means the server could not be reached. */
class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

// localStorage only ever holds the sign-in token.
const TokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

/** A rejected or expired token means the user has to sign in again. */
function handleExpiredSession() {
  TokenStore.clear();
  window.location.href = "/login?reason=expired";
}

const SERVER_UNAVAILABLE = "Server unavailable, please try again later";

/** Used only when the server gives no readable "detail". */
const STATUS_MESSAGES = {
  401: "Please sign in to continue.",
  403: "You do not have access to this page.",
  404: "This item was not found.",
  409: "This action is not possible in the current state.",
  413: "This file is too large.",
  422: "Please check the information you entered.",
};

/** Turns a FastAPI validation item into a sentence, such as "Email: value is not valid". */
function readValidationItem(item) {
  const field = String(item.loc?.at(-1) ?? "").replaceAll("_", " ");
  const message = String(item.msg ?? "").replace(/^Value error, /, "");
  return field ? `${field[0].toUpperCase()}${field.slice(1)}: ${message}` : message;
}

/** Reads FastAPI errors: "detail" is a string, or a list for validation errors. */
function readErrorMessage(status, data) {
  if (typeof data?.detail === "string") return data.detail;
  if (Array.isArray(data?.detail)) return data.detail.map(readValidationItem).join(" ");
  return STATUS_MESSAGES[status] ?? "Something went wrong on the server. Please try again.";
}

async function request(path, { method = "GET", json, body, headers = {}, signedIn = true } = {}) {
  const token = signedIn ? TokenStore.get() : null;
  if (token) headers.Authorization = `Bearer ${token}`;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { method, headers, body });
  } catch {
    throw new ApiError(0, SERVER_UNAVAILABLE);
  }

  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);

  if (response.status === 401 && token) {
    handleExpiredSession();
  }
  if (!response.ok) {
    throw new ApiError(response.status, readErrorMessage(response.status, data));
  }
  return data;
}

async function requestBlob(path) {
  const headers = {};
  const token = TokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { headers });
  } catch {
    throw new ApiError(0, SERVER_UNAVAILABLE);
  }

  if (response.status === 401 && token) handleExpiredSession();
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new ApiError(response.status, readErrorMessage(response.status, data));
  }
  return response.blob();
}

const API = {
  /**
   * OAuth2 login: the form field is "username" but it holds the email.
   * signedIn is false so an old token cannot turn a wrong password into "session expired".
   */
  login(email, password) {
    return request(ENDPOINTS.login, {
      method: "POST",
      body: new URLSearchParams({ username: email, password }),
      signedIn: false,
    });
  },
  register(account) {
    return request(ENDPOINTS.register, { method: "POST", json: account, signedIn: false });
  },
  getMe: () => request(ENDPOINTS.me),
  /** Always the same answer, whether the email has an account or not. */
  forgotPassword(email) {
    return request(ENDPOINTS.forgotPassword, { method: "POST", json: { email }, signedIn: false });
  },
  /** Signed-in user (admin or factory): the current password is checked again. */
  changePassword(currentPassword, newPassword) {
    return request(ENDPOINTS.changePassword, {
      method: "POST",
      json: { current_password: currentPassword, new_password: newPassword },
    });
  },
  resetPassword(token, password) {
    return request(ENDPOINTS.resetPassword, {
      method: "POST",
      json: { token, password },
      signedIn: false,
    });
  },

  getMyFactory: () => request(ENDPOINTS.myFactory),
  updateMyFactory: (factory) => request(ENDPOINTS.myFactory, { method: "PUT", json: factory }),

  getPublishedStandards: () => request(ENDPOINTS.publishedStandards),

  getStandards: () => request(`${ENDPOINTS.standards}?skip=0&limit=100`),
  getStandard: (id) => request(`${ENDPOINTS.standards}${encodeURIComponent(id)}`),
  createStandard: (formData) =>
    request(ENDPOINTS.standards, { method: "POST", body: formData }),
  deleteStandard: (id) =>
    request(`${ENDPOINTS.standards}${encodeURIComponent(id)}`, { method: "DELETE" }),
  getStandardVersion: (standardId, versionNumber) =>
    request(
      `${ENDPOINTS.standards}${encodeURIComponent(standardId)}/versions/${encodeURIComponent(versionNumber)}`,
    ),
  getStandardVersionPdf: (standardId, versionNumber) =>
    requestBlob(
      `${ENDPOINTS.standards}${encodeURIComponent(standardId)}/versions/${encodeURIComponent(versionNumber)}/pdf`,
    ),
  extractStandardCriteria: (standardId, versionNumber) =>
    request(
      `${ENDPOINTS.agents}/standards/${encodeURIComponent(standardId)}/versions/${encodeURIComponent(versionNumber)}/extract-criteria`,
      { method: "POST" },
    ),
  /** Agent 1 queued in the worker: waiting, running, success or error. */
  getExtractionStatus: (taskId) =>
    request(`${ENDPOINTS.agents}/extractions/${encodeURIComponent(taskId)}`),
  replaceStandardVersionCriteria: (standardId, versionNumber, criteria) =>
    request(
      `${ENDPOINTS.standards}${encodeURIComponent(standardId)}/versions/${encodeURIComponent(versionNumber)}/criteria`,
      { method: "PUT", json: { criteria } },
    ),
  /** DRAFT → PUBLISHED. The API refuses it while Agent 1 has not extracted the criteria. */
  publishStandardVersion: (standardId, versionNumber) =>
    request(
      `${ENDPOINTS.standards}${encodeURIComponent(standardId)}/versions/${encodeURIComponent(versionNumber)}/publish`,
      { method: "POST" },
    ),

  /** PUBLISHED → CLOSED: factories can no longer apply to it. Existing requests keep it. */
  closeStandardVersion: (standardId, versionNumber) =>
    request(
      `${ENDPOINTS.standards}${encodeURIComponent(standardId)}/versions/${encodeURIComponent(versionNumber)}/close`,
      { method: "POST" },
    ),

  getApplications(status = "") {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    return request(`${ENDPOINTS.applications}${query}`);
  },
  getApplication: (id) => request(`${ENDPOINTS.applications}/${id}`),
  createApplication(standardVersionId) {
    return request(ENDPOINTS.applications, {
      method: "POST",
      json: { standard_version_id: standardVersionId },
    });
  },
  uploadDocument(applicationId, documentType, file) {
    const body = new FormData();
    body.append("document_type", documentType);
    body.append("file", file);
    return request(`${ENDPOINTS.applications}/${applicationId}/documents`, { method: "POST", body });
  },
  /** Changes the standard version, only while no analysis has run (README 12, rule 4). */
  updateApplication(id, standardVersionId) {
    return request(`${ENDPOINTS.applications}/${id}`, {
      method: "PATCH",
      json: { standard_version_id: standardVersionId },
    });
  },
  /** DRAFT or NEEDS_REVISION to PENDING. The API checks that all required documents exist. */
  submitApplication: (id) => request(`${ENDPOINTS.applications}/${id}/submit`, { method: "POST" }),
  /** PENDING to CANCELLED, only if no analysis ever ran. */
  cancelApplication(id, reason) {
    return request(`${ENDPOINTS.applications}/${id}/cancel`, { method: "POST", json: { reason } });
  },
  /** To WITHDRAWN, after at least one analysis. */
  withdrawApplication(id, reason) {
    return request(`${ENDPOINTS.applications}/${id}/withdraw`, { method: "POST", json: { reason } });
  },
  /** Deletes a DRAFT and its files. */
  deleteDraft: (id) => request(`${ENDPOINTS.applications}/${id}`, { method: "DELETE" }),

  getProgress: (id) => request(`${ENDPOINTS.applications}/${id}/progress`),
  getResult: (id) => request(`${ENDPOINTS.applications}/${id}/result`),

  getAdminDocumentFile: (applicationId, documentId) =>
    requestBlob(
      `/api/admin/applications/${encodeURIComponent(applicationId)}/documents/${encodeURIComponent(documentId)}/file`,
    ),
  getAdminReportPdf: (applicationId) =>
    requestBlob(
      `/api/admin/applications/${encodeURIComponent(applicationId)}/report/pdf`,
    ),
};
