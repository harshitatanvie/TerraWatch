export type UserRole = 'ADMIN' | 'LAND_OFFICER' | 'VIEWER';

export interface User {
  id: string;
  email: string;
  full_name: string;
  department: string;
  phone: string;
  role: UserRole;
  is_active: boolean;
  is_demo: boolean;
  last_login_at?: string | null;
  created_at?: string;
}

export interface Parcel {
  id: string;
  parcel_code: string;
  name: string;
  ownership_category: string;
  state: string;
  district: string;
  locality: string;
  centroid_lat: number;
  centroid_lon: number;
  area_sqm: number;
  perimeter_m: number;
  projected_crs: string;
  source_crs: string;
  bbox: { minx: number; miny: number; maxx: number; maxy: number };
  uploaded_filename: string;
  verification_status: string;
  description: string;
  is_demo: boolean;
  version: number;
  created_at?: string;
  updated_at?: string;
  geom_geojson?: GeoJSON.Geometry;
  ownership_records?: Array<{
    id: string;
    reference_number: string;
    owner_authority: string;
    record_type: string;
    effective_date?: string;
    notes: string;
    is_verified: boolean;
  }>;
  cases_count?: number;
  history?: Array<{
    id: string;
    action: string;
    actor_email: string;
    summary: string;
    created_at?: string;
  }>;
}

export interface SatelliteImage {
  id: string;
  image_code: string;
  title: string;
  parcel_id?: string | null;
  filename: string;
  file_format: string;
  file_size_bytes: number;
  acquisition_date: string;
  source_provider: string;
  crs?: string | null;
  is_georeferenced: boolean;
  preview_only: boolean;
  bounds?: { minx: number; miny: number; maxx: number; maxy: number } | null;
  width_px?: number | null;
  height_px?: number | null;
  band_count?: number | null;
  resolution_m?: number | null;
  cloud_cover_pct?: number | null;
  normalization_status: string;
  notes: string;
  is_demo: boolean;
  preview_url?: string | null;
  created_at?: string;
}

export interface DetectionRun {
  id: string;
  run_code: string;
  image_id?: string | null;
  parcel_id?: string | null;
  mode: string;
  model_name: string;
  model_checkpoint: string;
  status: string;
  confidence_threshold: number;
  iou_threshold: number;
  tile_size: number;
  tile_overlap: number;
  tiles_processed: number;
  buildings_detected: number;
  error_message?: string | null;
  summary: Record<string, unknown>;
  is_demo: boolean;
  created_at?: string;
}

export interface DetectedBuilding {
  id: string;
  building_code: string;
  label: string;
  confidence: number;
  source: string;
  change_status: string;
  detected_date: string;
  centroid_lat: number;
  centroid_lon: number;
  area_sqm: number;
  projected_crs: string;
  is_demo: boolean;
  geom_geojson?: GeoJSON.Geometry;
}

export interface ChangeComparison {
  id: string;
  comparison_code: string;
  parcel_id?: string | null;
  historical_date: string;
  recent_date: string;
  status: string;
  method: string;
  new_buildings_count: number;
  removed_buildings_count: number;
  modified_buildings_count: number;
  unchanged_buildings_count: number;
  net_area_change_sqm: number;
  pixel_diff_pct?: number | null;
  uncertainty_flag: boolean;
  uncertainty_reasons: string[];
  details: Record<string, unknown>;
  is_demo: boolean;
  created_at?: string;
}

export interface RiskAssessment {
  total_score: number;
  risk_category: string;
  is_provisional: boolean;
  data_quality_label: string;
  weights: Record<string, number>;
  factors: Record<
    string,
    { raw_score: number; weight: number; contribution: number; detail: string }
  >;
  explanation: string;
  formula_version: string;
}

export interface EncroachmentCase {
  id: string;
  case_code: string;
  parcel_id: string;
  parcel_code?: string;
  parcel_name?: string;
  district?: string;
  ownership_category?: string;
  building_id: string;
  building_code?: string;
  building_change_status?: string;
  assigned_officer_id?: string | null;
  assigned_officer_name?: string | null;
  intersection_type: string;
  overlap_area_sqm: number;
  building_area_sqm: number;
  overlap_percentage: number;
  boundary_distance_m: number;
  boundary_tolerance_m: number;
  overlap_geom_geojson?: GeoJSON.Geometry | null;
  parcel_geom_geojson?: GeoJSON.Geometry | null;
  building_geom_geojson?: GeoJSON.Geometry | null;
  centroid_lat: number;
  centroid_lon: number;
  detection_confidence: number;
  risk_score: number;
  risk_category: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  status: 'NEW' | 'UNDER_REVIEW' | 'VERIFICATION_REQUIRED' | 'VERIFIED' | 'DISMISSED' | 'RESOLVED';
  detection_date: string;
  officer_remarks: string;
  decision_reason: string;
  verification_reference: string;
  legal_disclaimer: string;
  is_demo: boolean;
  created_at?: string;
  updated_at?: string;
  risk_assessment?: RiskAssessment;
  evidence?: Array<{
    id: string;
    filename: string;
    content_type: string;
    file_size_bytes: number;
    evidence_type: string;
    caption: string;
    download_url: string;
    created_at?: string;
  }>;
  history?: Array<{
    id: string;
    actor_name: string;
    action: string;
    from_status?: string | null;
    to_status?: string | null;
    remarks: string;
    created_at?: string;
  }>;
}

export interface AnalyticsOverview {
  total_monitored_parcels: number;
  total_monitored_area_sqm: number;
  total_restricted_zones: number;
  total_detected_buildings: number;
  newly_detected_buildings: number;
  potential_encroachment_cases: number;
  critical_cases: number;
  high_cases: number;
  cases_under_verification: number;
  verified_cases: number;
  dismissed_cases: number;
  resolved_cases: number;
  potentially_affected_area_sqm: number;
  avg_risk_score: number;
  contains_demo_data: boolean;
}

export interface ReportItem {
  id: string;
  report_code: string;
  title: string;
  report_type: string;
  export_format: string;
  file_size_bytes: number;
  is_demo: boolean;
  download_url: string;
  created_at?: string;
}

export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  severity: 'INFO' | 'WARNING' | 'CRITICAL';
  entity_type: string;
  entity_id: string;
  is_read: boolean;
  created_at?: string;
}

export interface AuditLogItem {
  id: string;
  actor_email: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string;
  summary: string;
  ip_address: string;
  created_at?: string;
}
