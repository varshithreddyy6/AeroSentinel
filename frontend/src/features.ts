import {
  Radar,
  Video,
  Activity,
  ScanSearch,
  Bell,
  Images,
  Bot,
  FileText,
  Clock,
  FlaskConical,
  BarChart3,
  ShieldCheck,
  Plane,
  type LucideIcon,
} from "lucide-react";

export interface FeatureDef {
  id: string;
  title: string;
  description: string;
  path: string;
  icon: LucideIcon;
  category: "Monitoring & Intelligence" | "Security Investigation" | "AI Capabilities" | "System & Validation";
  status?: string;
}

export const FEATURES: FeatureDef[] = [
  {
    id: "monitoring",
    title: "Live Drone Monitoring",
    description:
      "Start, pause and stop a simulated drone monitoring session and watch telemetry stream in real time.",
    path: "/monitoring",
    icon: Radar,
    category: "Monitoring & Intelligence",
    status: "Simulated telemetry",
  },
  {
    id: "mission-control",
    title: "Mission Control",
    description:
      "Integrated patrol replay: video frames, drone telemetry, site map, incidents and timeline synchronized to a single mission clock.",
    path: "/mission-control",
    icon: Plane,
    category: "Monitoring & Intelligence",
    status: "Simulated patrol replay",
  },
  {
    id: "live-operations",
    title: "Live Operations",
    description:
      "Simulated live patrol: real frame-by-frame video analysis with synchronized telemetry, mission state machine, incident stream and object tracks.",
    path: "/live-operations",
    icon: Radar,
    category: "Monitoring & Intelligence",
    status: "Simulated live feed",
  },
  {
    id: "video-analysis",
    title: "Video Analysis",
    description:
      "Upload surveillance video or images; frames are extracted, analyzed by the vision pipeline and indexed.",
    path: "/video-analysis",
    icon: Video,
    category: "Monitoring & Intelligence",
    status: "OpenCV + vision model",
  },
  {
    id: "telemetry",
    title: "Telemetry Monitoring",
    description:
      "Inspect altitude, battery, speed, heading and position history with validated telemetry records.",
    path: "/telemetry",
    icon: Activity,
    category: "Monitoring & Intelligence",
    status: "Validated records",
  },
  {
    id: "events",
    title: "Event Detection & Activity Logs",
    description:
      "Correlated security events grouped from observations across time - not one incident per frame.",
    path: "/events",
    icon: ScanSearch,
    category: "Security Investigation",
    status: "Rule-based correlation",
  },
  {
    id: "alerts",
    title: "Security Alerts",
    description:
      "Rule-triggered alerts with severity, evidence and frame references, including acknowledgment.",
    path: "/alerts",
    icon: Bell,
    category: "Security Investigation",
    status: "Live alert engine",
  },
  {
    id: "frames",
    title: "Frame Explorer & Search",
    description:
      "Search every indexed frame by description, object, location or time range using full-text indexing.",
    path: "/frames",
    icon: Images,
    category: "Security Investigation",
    status: "SQLite FTS5 index",
  },
  {
    id: "analyst",
    title: "AI Security Analyst",
    description:
      "Ask evidence-backed questions about the session; the agent retrieves records with database tools.",
    path: "/analyst",
    icon: Bot,
    category: "AI Capabilities",
    status: "Tool-calling agent",
  },
  {
    id: "event-summaries",
    title: "Contextual Event Summaries",
    description:
      "AI-generated narratives for each event, explaining what happened and the evidence behind it.",
    path: "/event-summaries",
    icon: FileText,
    category: "AI Capabilities",
    status: "Context-grounded",
  },
  {
    id: "summaries",
    title: "Video Summarization",
    description:
      "Concise session summaries built from stored events, observations and telemetry - never generic.",
    path: "/summaries",
    icon: Clock,
    category: "AI Capabilities",
    status: "Evidence-derived",
  },
  {
    id: "demo-scenarios",
    title: "Demo Scenarios",
    description:
      "Load deterministic scenarios: normal activity, repeated entry, midnight loitering, safety and more.",
    path: "/demo-scenarios",
    icon: FlaskConical,
    category: "System & Validation",
    status: "Reproducible",
  },
  {
    id: "analytics",
    title: "System Analytics",
    description:
      "Aggregate monitoring statistics, object distribution and session activity across the platform.",
    path: "/analytics",
    icon: BarChart3,
    category: "System & Validation",
    status: "Live statistics",
  },
  {
    id: "system",
    title: "Testing & System Information",
    description:
      "API health, configuration, database status and the automated test suite results.",
    path: "/system",
    icon: ShieldCheck,
    category: "System & Validation",
    status: "Diagnostics",
  },
];
