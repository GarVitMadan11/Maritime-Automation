// ── Seed Records ────────────────────────────────────────────────────────────
export const SEED_RECORDS = [];

// ── Demo Emails for Pipeline Simulation ─────────────────────────────────────
export const DEMO_EMAILS = [];

// ── Opt-in Demo Fixtures (Loaded only when demo mode is enabled) ───────────
export const DEMO_RECORD_FIXTURES = [
  {
    id: "MDP-20260721-7101",
    ts: "2026-07-21T08:05:00Z",
    vessel: "MSC MAYA",
    container: "MSCU4172563",
    pod: "New York",
    deadline: "2026-07-28",
    status: "clean",
    carrier: "MSC",
    daysLeft: 6,
    doc: "MSC_Notice_4172563.pdf",
    accuracy: 100,
    failures: [],
  },
  {
    id: "MDP-20260721-7102",
    ts: "2026-07-21T08:17:00Z",
    vessel: "MAERSK ELBA",
    container: "MAEU6029104",
    pod: "Savannah",
    deadline: "2026-07-25",
    status: "urgent",
    carrier: "MAERSK",
    daysLeft: 3,
    doc: "Maersk_Arrival_6029104.eml",
    accuracy: 97,
    failures: [],
  },
  {
    id: "MDP-20260721-7103",
    ts: "2026-07-21T08:41:00Z",
    vessel: "CMA CGM MARCO POLO",
    container: "CMAU5421187",
    pod: "Norfolk",
    deadline: "2026-07-24",
    status: "critical",
    carrier: "CMA CGM",
    daysLeft: 2,
    doc: "CMA_CGM_AN_5421187.pdf",
    accuracy: 95,
    failures: [],
  },
  {
    id: "MDP-20260721-7104",
    ts: "2026-07-21T09:03:00Z",
    vessel: "ZIM VIRGINIA",
    container: null,
    pod: "Charleston",
    deadline: null,
    status: "exception",
    carrier: "ZIM",
    daysLeft: null,
    doc: "ZIM_notice_missing_fields.msg",
    accuracy: 62,
    failures: [
      "container_id: field not found in document",
      "free_time_deadline: field not found - CRITICAL: demurrage exposure unknown",
    ],
  },
  {
    id: "MDP-20260721-7105",
    ts: "2026-07-21T09:19:00Z",
    vessel: "ONE HARMONY",
    container: "ONEU3208441",
    pod: "Houston",
    deadline: "2026-07-30",
    status: "clean",
    carrier: "ONE",
    daysLeft: 8,
    doc: "ONE_AN_3208441.pdf",
    accuracy: 100,
    failures: [],
  },
];

export const DEMO_EMAIL_FIXTURES = [
  {
    from: "noreply@msc.com",
    subject: "Arrival Notice - MSC MAYA - New York",
    vessel: "MSC MAYA",
    container: "MSCU4172563",
    pod: "New York",
    deadline: "2026-07-28",
    carrier: "MSC",
    status: "clean",
    daysLeft: 6,
    doc: "MSC_Notice_4172563.pdf",
    accuracy: 100,
    failures: [],
    confidence: 0.99,
  },
  {
    from: "notices@maersk.com",
    subject: "Arrival Notice - MAERSK ELBA - Savannah",
    vessel: "MAERSK ELBA",
    container: "MAEU6029104",
    pod: "Savannah",
    deadline: "2026-07-25",
    carrier: "MAERSK",
    status: "urgent",
    daysLeft: 3,
    doc: "Maersk_Arrival_6029104.eml",
    accuracy: 97,
    failures: [],
    confidence: 0.96,
  },
  {
    from: "ops@zim.com",
    subject: "Arrival Notice - ZIM VIRGINIA - Charleston",
    vessel: "ZIM VIRGINIA",
    container: null,
    pod: "Charleston",
    deadline: null,
    carrier: "ZIM",
    status: "exception",
    daysLeft: null,
    doc: "ZIM_notice_missing_fields.msg",
    accuracy: 62,
    failures: [
      "container_id: field not found in document",
      "free_time_deadline: field not found - CRITICAL: demurrage exposure unknown",
    ],
    reason: "Missing free time deadline in carrier notice",
    confidence: 0.62,
  },
];

export function cloneDemoRecords() {
  return DEMO_RECORD_FIXTURES.map((record, idx) => ({
    ...record,
    id: `${record.id}-D${idx + 1}`,
    ts: new Date(Date.now() - idx * 6 * 60 * 1000).toISOString(),
  }));
}

export function cloneDemoEmails() {
  return DEMO_EMAIL_FIXTURES.map((email) => ({ ...email }));
}

// ── Carrier Brand Colors ─────────────────────────────────────────────────────
export const CARRIER_COLORS = {
  MSC:           "#1A4FA3",
  MAERSK:        "#00243D",
  "CMA CGM":     "#E8192C",
  EVERGREEN:     "#1D6A39",
  ONE:           "#F7941D",
  ZIM:           "#003087",
  "HAPAG-LLOYD": "#F07C00",
  "YANG MING":   "#1D3E8A",
};

// ── Pipeline Simulation Steps ────────────────────────────────────────────────
export const buildPipelineSteps = (email) => {
  if (!email) return [];
  return [
    { icon: "ti-wifi",         color: "#00dce5", msg: `Connecting to freight mailbox (imap.gmail.com)…`,           ms: 350 },
    { icon: "ti-lock",         color: "#00dce5", msg: `Monitoring INBOX for carrier arrival notices — ${email.from}`, ms: 450 },
    { icon: "ti-mail-opened",  color: "#b9caca", msg: `New notice detected: "${email.subject}"`,                   ms: 550 },
    { icon: "ti-scan",         color: "#b9caca", msg: `Parsing: Vessel, Container Number, POD, Last Free Day…`,    ms: 600 },
    { icon: "ti-shield-check", color: email.status === "exception" ? "#f87171" : "#4ade80",
      msg: email.status === "exception"
        ? `Audit failed: Discrepancy detected → routing to EXCEPTION DESK`
        : `Audit passed: Core LFD data points confirmed → auto-approved`,                                         ms: 700 },
    { icon: "ti-circle-check", color: "#4ade80", msg: `LFD entry active: ${new Date().toISOString().slice(0,19)}Z`, ms: 300 },
  ];
};
