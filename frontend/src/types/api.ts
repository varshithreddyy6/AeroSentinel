/* API domain types shared across the frontend. */

export interface User {
  id: string;
  email: string;
  created_at?: string;
}

export interface MonitoringSession {
  id: string;
  name: string;
  drone_id: string;
  status: "idle" | "running" | "paused" | "stopped";
  start_time: string | null;
  end_time: string | null;
  created_at: string | null;
}

export interface Telemetry {
  id: string;
  session_id: string;
  timestamp: string;
  latitude: number;
  longitude: number;
  zone: string;
  altitude: number;
  speed: number;
  heading: number;
  battery: number;
  flight_status: string;
  is_simulated: boolean;
}

export interface DetectedObject {
  id: string;
  category: string;
  description: string;
  attributes: Record<string, unknown>;
  confidence: number | null;
  correlation_id: string | null;
}

export interface Frame {
  id: string;
  video_id: string;
  session_id: string;
  frame_number: number;
  timestamp: string;
  image_path: string;
  caption: string;
  location: string;
  altitude: number | null;
  drone_location: Record<string, unknown>;
  metadata: {
    objects?: DetectedObject[];
    scene?: string;
    activity?: string;
    vision_provider?: string;
    simulated?: boolean;
    confidence_available?: boolean;
  };
  objects: DetectedObject[];
}

export interface SecurityEvent {
  id: string;
  session_id: string;
  category: string;
  start_time: string;
  end_time: string | null;
  location: string;
  description: string;
  severity: "critical" | "high" | "medium" | "low" | "info";
  evidence: Record<string, unknown>;
  status: string;
}

export interface Alert {
  id: string;
  event_id: string | null;
  session_id: string;
  category: string;
  severity: "critical" | "high" | "medium" | "low";
  message: string;
  evidence: Record<string, unknown>;
  acknowledged: boolean;
  acknowledged_at: string | null;
  created_at: string;
}

export interface Video {
  id: string;
  session_id: string;
  filename: string;
  duration_seconds: number | null;
  sample_interval: number;
  processing_status: "pending" | "processing" | "completed" | "failed";
  frames_processed: number;
  error_message: string | null;
  created_at: string | null;
}

export interface AnalystToolCall {
  tool: string;
  arguments: Record<string, unknown>;
  result_summary: string;
}

export interface ChatResponse {
  conversation_id: string;
  answer: string;
  tool_calls: AnalystToolCall[];
  evidence: Record<string, unknown>;
  model_backend: string;
}

export interface Conversation {
  id: string;
  title: string;
  session_id: string | null;
  created_at: string;
  message_count: number;
}

export interface DashboardSummary {
  total_sessions: number;
  active_sessions: number;
  total_videos: number;
  total_frames: number;
  total_objects: number;
  total_events: number;
  total_alerts: number;
  unacknowledged_alerts: number;
  latest_telemetry: Telemetry | null;
  recent_alerts: Alert[];
  recent_events: SecurityEvent[];
  object_type_counts: Record<string, number>;
  session_summaries: Array<{
    session_id: string;
    name: string;
    status: string;
    frames: number;
    alerts: number;
  }>;
}
